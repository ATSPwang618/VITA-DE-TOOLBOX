"""Core decryption pipeline for VitaPKGDecryptor.

Pipeline:
    1. pkg2zip -x <pkg> <zRIF>      -> NPDRM folder (with work.bin)
    2. psvpfsparser -k <klicensee> -> decrypted PFS files
    3. every SELF file in the tree  -> self2elf -> ELF -> vita-make-fself -> fSELF
       (NPDRM headers restored with DRM type cleared; eboot Authority ID optional)
    4. param.sfo / clearsign / head.bin / optional VPK

The SELF rewrite mirrors the proven approach used by SuleMareVientu's
PSVitaNPDRMDecryptor, but is implemented in Python and driven by our GUI.
"""

from __future__ import annotations

import base64
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Optional

from .vendor import keyflate

APP_NAME = "VitaPKGDecryptor"
APP_VERSION = "1.0.0"

SELF_MAGIC = b"SCE\x00"
ELF_MAGIC = b"\x7fELF"
NPDRM_MAGIC = bytes([0x05, 0x00, 0x00, 0x00, 0x10, 0x01, 0x00, 0x00])
BOOT_PARAMS_MAGIC = bytes([0x06, 0x00, 0x00, 0x00, 0x10, 0x01, 0x00, 0x00])
SELF_HEADER_SCAN = 0x2710
SELF_PIH_OFFSET = 0x80
SELF_PIH_SIZE = 0x20
SELF_BLOCK_SIZE = 0x110

TOOL_NAMES = ("pkg2zip.exe", "psvpfsparser.exe", "self2elf.exe", "vita-make-fself.exe")

LogFn = Callable[[str], None]


class JobError(Exception):
    """A user-facing failure with a readable explanation."""


@dataclass
class Options:
    keep_raw_elf: bool = False
    compress_fself: bool = False
    force_authid_patch: bool = False
    make_vpk: bool = False
    copy_head_bin: bool = False


@dataclass
class ItemResult:
    content_type: str
    title_id: str
    content_id: str
    output_path: str
    raw_elf_path: Optional[str] = None
    self_total: int = 0
    self_rewritten: int = 0
    self_skipped: int = 0
    self_failed: int = 0
    auth_patched: int = 0
    unity_detected: int = 0
    vpk_path: Optional[str] = None
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class ContentCandidate:
    content_type: str
    path: Path
    title_id: str
    dlc_id: Optional[str] = None


def resource_dir() -> Path:
    """Directory holding bundled external tools (also works inside PyInstaller)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "resources"  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent / "resources"


def tool_path(name: str) -> Path:
    path = resource_dir() / name
    if not path.is_file():
        raise JobError(f"缺少内置工具 {name}，请重新下载完整的 exe（不要只复制单个文件）。")
    return path


def verify_tools() -> dict[str, dict]:
    """Check that every bundled executable exists and can be launched."""
    checks: dict[str, dict] = {}
    invocations = {
        "pkg2zip.exe": ["-h"],
        "psvpfsparser.exe": ["-h"],
        "self2elf.exe": [],
        "vita-make-fself.exe": [],
    }
    for name in TOOL_NAMES:
        info: dict = {"path": str(resource_dir() / name)}
        try:
            path = tool_path(name)
            info["exists"] = True
            info["size"] = path.stat().st_size
            rc, out = run_tool([path, *invocations[name]])
            info["launch_returncode"] = rc
            info["usage_seen"] = bool(
                re.search(r"usage|options|parameters", out, re.IGNORECASE)
            )
            info["launch_ok"] = info["usage_seen"]
        except Exception as exc:  # pragma: no cover - diagnostic path
            info["exists"] = info.get("exists", False)
            info["launch_ok"] = False
            info["error"] = str(exc)
        checks[name] = info
    return checks


def _win_short_path(path: Path) -> str:
    if os.name != "nt":
        return str(path)
    try:
        import ctypes

        buf = ctypes.create_unicode_buffer(32768)
        length = ctypes.windll.kernel32.GetShortPathNameW(str(path), buf, len(buf))
        if length:
            return buf.value
    except Exception:
        pass
    return str(path)


def run_tool(args: list, cwd: Optional[Path] = None, timeout: Optional[int] = None) -> tuple[int, str]:
    """Run a bundled console tool without flashing a console window."""
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    try:
        completed = subprocess.run(
            [str(a) for a in args],
            cwd=str(cwd) if cwd else None,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            creationflags=creationflags,
        )
    except FileNotFoundError as exc:
        raise JobError(f"找不到可执行文件：{args[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise JobError(f"工具执行超时：{Path(str(args[0])).name}") from exc
    output = completed.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n")
    return completed.returncode, output


def _tail(text: str, max_lines: int = 15, max_chars: int = 2500) -> str:
    lines = [line.rstrip() for line in text.strip().splitlines() if line.strip()]
    result = "\n".join(lines[-max_lines:])
    return result[-max_chars:]


def _format_output_for_log(text: str, max_lines: int = 12) -> str:
    lines = [line.strip() for line in text.replace("\r", "\n").split("\n") if line.strip()]
    # Strip terminal progress artifacts but keep meaningful lines.
    lines = [re.sub(r"\s+", " ", line) for line in lines]
    if len(lines) > max_lines:
        lines = lines[:6] + ["..."] + lines[-(max_lines - 7):]
    return "\n".join(lines)


def rif_from_zrif(zrif: str) -> bytes:
    """Decode a zRIF string into its raw 512-byte RIF structure."""
    cleaned = "".join((zrif or "").split())
    if not cleaned:
        raise JobError("zRIF 密钥不能为空。")
    try:
        padded = cleaned + "=" * (-len(cleaned) % 4)
        compressed = base64.b64decode(padded)
        raw = keyflate.inflate_key(compressed)
    except Exception as exc:
        raise JobError("zRIF 密钥格式无效，无法解析。请检查是否复制完整。") from exc
    if not raw or len(raw) < 0x60:
        raise JobError("zRIF 密钥内容无效（解出的授权数据过短）。")
    return raw


def klicensee_from_rif(rif: bytes) -> str:
    key = bytes(rif[0x50:0x60])
    if not key or not any(key):
        raise JobError("zRIF 中没有有效的 klicensee 密钥。")
    return key.hex().upper()


def is_self_file(path: Path) -> bool:
    try:
        with open(path, "rb") as handle:
            return handle.read(4) == SELF_MAGIC
    except OSError:
        return False


def _read_magic(path: Path) -> bytes:
    try:
        with open(path, "rb") as handle:
            return handle.read(4)
    except OSError:
        return b""


def contains_ascii(path: Path, needle: bytes) -> bool:
    """Chunked substring search (used for UnityPlayer detection)."""
    overlap = max(len(needle) - 1, 0)
    tail = b""
    try:
        with open(path, "rb") as handle:
            while True:
                chunk = handle.read(1024 * 1024)
                if not chunk:
                    return False
                data = tail + chunk
                if needle in data:
                    return True
                tail = data[-overlap:] if overlap else b""
    except OSError:
        return False


# ---------------------------------------------------------------------------
# param.sfo helpers
# ---------------------------------------------------------------------------


def parse_sfo(data: bytes) -> dict[str, tuple[int, bytes]]:
    if len(data) < 20 or data[:4] != b"\x00PSF":
        raise JobError("param.sfo 文件头无效。")
    key_table, data_table, count = struct.unpack_from("<III", data, 8)
    result: dict[str, tuple[int, bytes]] = {}
    for index in range(count):
        entry_offset = 20 + index * 16
        if entry_offset + 16 > len(data):
            break
        key_offset, fmt, length, _max_len, data_offset = struct.unpack_from(
            "<HHIII", data, entry_offset
        )
        key_start = key_table + key_offset
        key_end = data.find(b"\x00", key_start)
        if key_end < 0:
            key_end = len(data)
        key = data[key_start:key_end].decode("utf-8", errors="replace")
        value_start = data_table + data_offset
        result[key] = (fmt, data[value_start : value_start + length])
    return result


def read_sfo_file(path: Path) -> dict[str, tuple[int, bytes]]:
    try:
        return parse_sfo(path.read_bytes())
    except OSError as exc:
        raise JobError(f"无法读取 {path.name}。") from exc


def sfo_string(values: dict[str, tuple[int, bytes]], key: str) -> str:
    entry = values.get(key)
    if not entry:
        return ""
    return entry[1].rstrip(b"\x00").decode("utf-8", errors="replace")


def title_id_from_content_id(content_id: str) -> str:
    match = re.search(r"([A-Z]{4}\d{5})", content_id or "")
    return match.group(1) if match else ""


def patch_param_sfo(path: Path) -> bool:
    """Clear the 'Application is upgradable' bit in ATTRIBUTE (same as NPDRM Decryptor)."""
    if not path.is_file():
        return False
    data = bytearray(path.read_bytes())
    if len(data) < 20 or data[:4] != b"\x00PSF":
        return False
    key_table, data_table, count = struct.unpack_from("<III", data, 8)
    changed = False
    for index in range(count):
        entry_offset = 20 + index * 16
        if entry_offset + 16 > len(data):
            break
        key_offset, fmt, length, _max_len, data_offset = struct.unpack_from(
            "<HHIII", data, entry_offset
        )
        key_start = key_table + key_offset
        key_end = data.find(b"\x00", key_start)
        key = bytes(data[key_start:key_end]).decode("utf-8", errors="replace")
        if key != "ATTRIBUTE" or fmt != 0x0404 or length < 4:
            continue
        value_offset = data_table + data_offset
        if value_offset + 4 > len(data):
            continue
        value = int.from_bytes(data[value_offset : value_offset + 4], "big")
        if value & 1024:
            value &= ~1024
            data[value_offset : value_offset + 4] = value.to_bytes(4, "big")
            changed = True
    if changed:
        path.write_bytes(bytes(data))
    return changed


# ---------------------------------------------------------------------------
# SELF / fSELF header rewriting
# ---------------------------------------------------------------------------


def patch_fself_headers(
    original_self: Path,
    new_self: Path,
    *,
    force_authid: bool,
    is_unity: bool,
    is_eboot: bool,
) -> dict[str, bool]:
    """Carry PIH/NPDRM/boot headers from the original SELF onto the rebuilt fSELF.

    This mirrors PSVitaNPDRMDecryptor's ReadSELFHeader/WriteSELFHeader byte layout:
      * PIH at 0x80 (0x20 bytes), optionally replaced by generic fSELF auth id
        (only for eboot.bin when requested or when the ELF is a Unity player).
      * NPDRM info block at the first NPDRM magic, then DRM type at +0x18 set to 0.
      * Boot params block at the first boot-params magic.
    """
    with open(original_self, "rb") as handle:
        original_scan = handle.read(SELF_HEADER_SCAN)
        handle.seek(SELF_PIH_OFFSET)
        pih = bytearray(handle.read(SELF_PIH_SIZE))

        if len(pih) != SELF_PIH_SIZE:
            raise JobError(f"{original_self.name} 头部过短，不是有效的 SELF 文件。")

        auth_patched = False
        if is_eboot and (force_authid or is_unity):
            pih[0:8] = bytes([0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x2F])
            auth_patched = True

        npdrm_offset = original_scan.find(NPDRM_MAGIC)
        boot_offset = original_scan.find(BOOT_PARAMS_MAGIC)

        npdrm_block = b""
        if npdrm_offset >= 0:
            handle.seek(npdrm_offset)
            npdrm_block = handle.read(SELF_BLOCK_SIZE)
        boot_block = b""
        if boot_offset >= 0:
            handle.seek(boot_offset)
            boot_block = handle.read(SELF_BLOCK_SIZE)

    new_size = new_self.stat().st_size
    if new_size < SELF_PIH_OFFSET + SELF_PIH_SIZE:
        raise JobError(f"{new_self.name} 的 fSELF 输出过短，无法回写头部。")
    with open(new_self, "r+b") as handle:
        if handle.read(4) != SELF_MAGIC:
            raise JobError(f"{new_self.name} 不是有效的 fSELF 输出。")
        handle.seek(SELF_PIH_OFFSET)
        handle.write(pih)

        if len(npdrm_block) == SELF_BLOCK_SIZE and npdrm_offset + SELF_BLOCK_SIZE <= new_size:
            handle.seek(npdrm_offset)
            handle.write(npdrm_block)
            handle.seek(npdrm_offset + 0x18)
            handle.write(b"\x00\x00\x00\x00")  # DRM type: none / unknown
        if len(boot_block) == SELF_BLOCK_SIZE and boot_offset + SELF_BLOCK_SIZE <= new_size:
            handle.seek(boot_offset)
            handle.write(boot_block)

    return {
        "auth_patched": auth_patched,
        "npdrm_header_restored": len(npdrm_block) == SELF_BLOCK_SIZE,
        "boot_params_restored": len(boot_block) == SELF_BLOCK_SIZE,
    }


def find_self_files(root: Path) -> list[Path]:
    found: list[Path] = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for filename in filenames:
            full = Path(dirpath) / filename
            try:
                if not full.is_file():
                    continue
            except OSError:
                continue
            if is_self_file(full):
                found.append(full)

    def sort_key(path: Path):
        rel = path.relative_to(root).as_posix().lower()
        is_root_eboot = path.parent == root and path.name.lower() == "eboot.bin"
        is_named_eboot = path.name.lower() == "eboot.bin"
        return (0 if is_root_eboot else 1 if is_named_eboot else 2, rel)

    found.sort(key=sort_key)
    return found


# ---------------------------------------------------------------------------
# Filesystem helpers
# ---------------------------------------------------------------------------


def remove_path(path: Path, log: Optional[LogFn] = None) -> None:
    try:
        if path.is_symlink() or path.is_file():
            try:
                os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
            except OSError:
                pass
            path.unlink()
        elif path.is_dir():
            def _onerror(func, p, _exc_info):
                try:
                    os.chmod(p, stat.S_IWRITE)
                    func(p)
                except OSError:
                    pass

            shutil.rmtree(path, onerror=_onerror)
    except FileNotFoundError:
        pass
    except OSError as exc:
        if log:
            log(f"  ! 清理失败：{path}（{exc}）")


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    candidate = path.with_name(path.name + "_dec")
    if not candidate.exists():
        return candidate
    for index in range(2, 1000):
        candidate = path.with_name(f"{path.name}_dec{index}")
        if not candidate.exists():
            return candidate
    raise JobError(f"无法为输出目录生成唯一名称：{path}")


def discover_contents(extract_dir: Path) -> list[ContentCandidate]:
    found: list[ContentCandidate] = []
    app_dir = extract_dir / "app"
    if app_dir.is_dir():
        for entry in sorted(app_dir.iterdir()):
            if entry.is_dir():
                found.append(ContentCandidate("app", entry, entry.name))
    patch_dir = extract_dir / "patch"
    if patch_dir.is_dir():
        for entry in sorted(patch_dir.iterdir()):
            if entry.is_dir():
                found.append(ContentCandidate("patch", entry, entry.name))
    addcont_dir = extract_dir / "addcont"
    if addcont_dir.is_dir():
        for title_dir in sorted(addcont_dir.iterdir()):
            if not title_dir.is_dir():
                continue
            for dlc_dir in sorted(title_dir.iterdir()):
                if dlc_dir.is_dir():
                    found.append(
                        ContentCandidate("addcont", dlc_dir, title_dir.name, dlc_dir.name)
                    )
    return found


def read_work_bin_key(content_dir: Path) -> Optional[str]:
    work_bin = content_dir / "sce_sys" / "package" / "work.bin"
    try:
        if work_bin.is_file() and work_bin.stat().st_size >= 0x60:
            key = work_bin.read_bytes()[0x50:0x60]
            if key and any(key):
                return key.hex().upper()
    except OSError:
        pass
    return None


def _final_target(out_root: Path, candidate: ContentCandidate) -> Path:
    if candidate.content_type == "app":
        base = out_root / candidate.title_id
    elif candidate.content_type == "patch":
        base = out_root / "patch" / candidate.title_id
    else:
        base = out_root / "addcont" / candidate.title_id / (candidate.dlc_id or "dlc")
    base.parent.mkdir(parents=True, exist_ok=True)
    return unique_path(base)


def _stage_pkg(pkg_path: Path, workdir: Path, tool_workdir: Path, log: LogFn) -> Path:
    if str(pkg_path).isascii():
        return pkg_path
    staged = tool_workdir / "input.pkg"
    try:
        os.link(pkg_path, staged)
        log("PKG 路径含非 ASCII 字符：已在工作目录创建硬链接供解包工具使用。")
        return staged
    except OSError:
        log("PKG 路径含非 ASCII 字符：正在复制到临时目录以兼容解包工具（大文件会多花一点时间）...")
        shutil.copy2(pkg_path, staged)
        return staged


def _process_self_files(
    pfs_out: Path,
    tool_pfs_out: Path,
    tmp_elf_dir: Path,
    tmp_work_dir: Path,
    raw_temp: Optional[Path],
    klic: str,
    options: Options,
    log: LogFn,
    warnings: list[str],
) -> dict[str, int]:
    targets = find_self_files(pfs_out)
    total = len(targets)
    log(f"扫描到 {total} 个 SELF 可执行文件（eboot.bin / BIN / 插件 / 无扩展名 SELF）")
    if total == 0:
        raise JobError("解密后的内容里没有发现任何 SELF 可执行文件，PFS 解密可能没有成功。")

    self2elf = tool_path("self2elf.exe")
    make_fself = tool_path("vita-make-fself.exe")
    rewritten = skipped = failed = auth_patched_count = unity_count = 0

    for index, path in enumerate(targets, start=1):
        rel = path.relative_to(pfs_out)
        rel_text = rel.as_posix()
        lower_name = path.name.lower()
        if lower_name == "right.suprx":
            skipped += 1
            log(f"[{index}/{total}] 跳过 {rel_text}（按兼容规则保留原文件）")
            warnings.append(f"{rel_text}: right.suprx 已跳过")
            continue

        log(f"[{index}/{total}] 解密 {rel_text} ...")
        tmp_elf = tmp_elf_dir / f"{index:04d}.elf"
        tmp_self = tmp_work_dir / f"{index:04d}.self"
        for stale in (tmp_elf, tmp_self):
            remove_path(stale)

        tool_original = tool_pfs_out / rel
        try:
            rc, out = run_tool([self2elf, tool_original, tmp_elf, klic])
            elf_ok = tmp_elf.is_file() and _read_magic(tmp_elf) == ELF_MAGIC
            if not elf_ok:
                detail = _tail(out)
                message = f"{rel_text}: self2elf 解密失败，已保留原文件"
                if lower_name == "eboot.bin":
                    raise JobError(
                        "eboot.bin 解密失败，无法生成可启动的 fSELF。"
                        "请确认 zRIF 与该 PKG 匹配、PKG 完整。\n" + (detail or "self2elf 未输出有效 ELF")
                    )
                failed += 1
                warnings.append(message + (f"（{detail}）" if detail else ""))
                log(f"  ! {message}" + (f"：{detail}" if detail else ""))
                continue

            is_unity = contains_ascii(tmp_elf, b"UnityPlayer")
            if is_unity:
                unity_count += 1

            if raw_temp is not None:
                raw_dest = raw_temp / rel.parent / (rel.name + ".elf")
                raw_dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(tmp_elf, raw_dest)

            make_cmd = [make_fself]
            if options.compress_fself:
                make_cmd.append("-c")
            make_cmd += [tmp_elf, tmp_self]
            rc, out = run_tool(make_cmd)
            new_ok = rc == 0 and tmp_self.is_file() and _read_magic(tmp_self) == SELF_MAGIC
            if not new_ok:
                detail = _tail(out)
                message = f"{rel_text}: fSELF 重封装失败，已保留原文件"
                if lower_name == "eboot.bin":
                    raise JobError(
                        "eboot.bin 重封装为 fSELF 失败，无法生成可启动游戏。\n"
                        + (detail or "vita-make-fself 未输出有效 SELF")
                    )
                failed += 1
                warnings.append(message + (f"（{detail}）" if detail else ""))
                log(f"  ! {message}" + (f"：{detail}" if detail else ""))
                continue

            info = patch_fself_headers(
                path,
                tmp_self,
                force_authid=options.force_authid_patch,
                is_unity=is_unity,
                is_eboot=lower_name == "eboot.bin",
            )
            if info["auth_patched"]:
                auth_patched_count += 1

            # Atomic replacement of the original SELF with the NPDRM-free fSELF.
            replacement = path.with_name(path.name + ".vitatmp")
            try:
                shutil.copyfile(tmp_self, replacement)
                os.replace(replacement, path)
            finally:
                if replacement.exists():
                    try:
                        replacement.unlink()
                    except OSError:
                        pass
            rewritten += 1
            tags = ["已去 NPDRM 并重签为 fSELF"]
            if info["auth_patched"]:
                tags.append("已修补 Authority ID")
            if is_unity and lower_name == "eboot.bin" and not info["auth_patched"]:
                tags.append("检测到 UnityPlayer")
            log(f"  ✓ {rel_text}：" + "，".join(tags))
        finally:
            for temp_file in (tmp_elf, tmp_self):
                remove_path(temp_file)

    return {
        "total": total,
        "rewritten": rewritten,
        "skipped": skipped,
        "failed": failed,
        "auth_patched": auth_patched_count,
        "unity_detected": unity_count,
    }


def _postprocess_content(
    content_out: Path,
    source_content: Path,
    options: Options,
    log: LogFn,
    warnings: list[str],
) -> None:
    sfo = content_out / "sce_sys" / "param.sfo"
    try:
        if patch_param_sfo(sfo):
            log("已修补 sce_sys/param.sfo（清除 upgradable 标记）")
    except OSError as exc:
        warnings.append(f"param.sfo 修补失败：{exc}")
        log(f"  ! param.sfo 修补失败：{exc}")

    retail_livearea = content_out / "sce_sys" / "retail" / "livearea"
    livearea = content_out / "sce_sys" / "livearea"
    if retail_livearea.is_dir():
        try:
            if livearea.exists():
                remove_path(livearea)
            retail_livearea.rename(livearea)
            retail_dir = content_out / "sce_sys" / "retail"
            if retail_dir.exists():
                shutil.rmtree(retail_dir)
            log("检测到试玩版结构：已将 sce_sys/retail/livearea 提升为 livearea")
        except OSError as exc:
            warnings.append(f"retail livearea 处理失败：{exc}")

    for name in ("clearsign", "keystone"):
        target = content_out / "sce_sys" / name
        if target.exists():
            remove_path(target)

    src_head = source_content / "sce_sys" / "package" / "head.bin"
    dst_head = content_out / "sce_sys" / "package" / "head.bin"
    if options.copy_head_bin:
        if src_head.is_file():
            try:
                dst_head.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_head, dst_head)
                log("已复制 sce_sys/package/head.bin（适用于直接放入 ux0:app 后 Refresh LiveArea）")
            except OSError as exc:
                warnings.append(f"head.bin 复制失败：{exc}")
                log(f"  ! head.bin 复制失败：{exc}")
        else:
            warnings.append("源目录没有 head.bin，无法复制")
            log("  ! 源目录没有 head.bin，跳过复制")
    elif dst_head.exists():
        # Clean output without head.bin is what VitaShell "Install folder" expects.
        remove_path(dst_head)


def _make_vpk(folder: Path, vpk_path: Path, log: LogFn) -> None:
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    log(f"正在生成 VPK：{vpk_path.name}（{len(files)} 个文件）...")
    with zipfile.ZipFile(
        vpk_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True
    ) as archive:
        for path in files:
            archive.write(path, path.relative_to(folder).as_posix())
    log(f"  ✓ VPK 已生成：{vpk_path}")


def _process_candidate(
    workdir: Path,
    tool_workdir: Path,
    candidate: ContentCandidate,
    index: int,
    out_root: Path,
    zrif_clean: str,
    rif_raw: bytes,
    options: Options,
    log: LogFn,
) -> ItemResult:
    content_rel = candidate.path.relative_to(workdir)
    tool_content = tool_workdir / content_rel
    warnings: list[str] = []

    title_id = candidate.title_id
    content_id = ""
    try:
        source_sfo = read_sfo_file(candidate.path / "sce_sys" / "param.sfo")
        content_id = sfo_string(source_sfo, "CONTENT_ID")
        sfo_title = title_id_from_content_id(content_id)
        if sfo_title and candidate.content_type == "app":
            title_id = sfo_title
    except JobError:
        pass
    if title_id != candidate.title_id and candidate.content_type == "app":
        # pkg2zip names the app folder after the Title ID; trust param.sfo only
        # when it matches the standard 9-character form.
        candidate = ContentCandidate(
            candidate.content_type, candidate.path, title_id, candidate.dlc_id
        )

    log(f"内容类型：{candidate.content_type}    标题 ID：{title_id}" + (f"    内容 ID：{content_id}" if content_id else ""))

    klic = read_work_bin_key(candidate.path)
    key_source = "work.bin"
    if not klic:
        klic = klicensee_from_rif(rif_raw)
        key_source = "zRIF"
    log(f"klicensee 来源：{key_source}")

    pfs_out = workdir / f"pfs_out_{index}"
    pfs_out.mkdir(parents=True, exist_ok=True)
    tool_pfs_out = tool_workdir / pfs_out.name
    parser = tool_path("psvpfsparser.exe")
    log("阶段 2/4：解密 PFS 文件系统（psvpfsparser）...")
    rc, out = run_tool([parser, "-k", klic, "-i", tool_content, "-o", tool_pfs_out])
    param_out = pfs_out / "sce_sys" / "param.sfo"
    if rc != 0 or not param_out.is_file():
        detail = _tail(out)
        raise JobError(
            "PFS 解密失败：没有生成有效的解密内容（sce_sys/param.sfo 缺失）。"
            "常见原因是 zRIF 与 PKG 不匹配、PKG 不是 PS Vita 内容，或内容已损坏。"
            + (f"\n\n工具输出：\n{detail}" if detail else "")
        )
    log("  ✓ PFS 已解密")

    tmp_elf_dir = workdir / "self_tmp_elf"
    tmp_work_dir = workdir / "self_tmp_work"
    tmp_elf_dir.mkdir(exist_ok=True)
    tmp_work_dir.mkdir(exist_ok=True)
    tool_tmp_elf_dir = tool_workdir / tmp_elf_dir.name
    tool_tmp_work_dir = tool_workdir / tmp_work_dir.name

    raw_temp: Optional[Path] = None
    if options.keep_raw_elf:
        raw_temp = workdir / f"raw_elf_{index}"
        raw_temp.mkdir(exist_ok=True)

    log("阶段 3/4：解密全部 SELF 可执行文件/插件并重签为 fSELF ...")
    stats = _process_self_files(
        pfs_out,
        tool_pfs_out,
        tool_tmp_elf_dir,
        tool_tmp_work_dir,
        raw_temp,
        klic,
        options,
        log,
        warnings,
    )

    if candidate.content_type == "app" and not (pfs_out / "eboot.bin").is_file():
        raise JobError("解密结果缺少 eboot.bin，无法作为可启动游戏安装。")

    log("阶段 4/4：修补参数与整理安装结构 ...")
    _postprocess_content(pfs_out, candidate.path, options, log, warnings)

    target = _final_target(out_root, candidate)
    target.parent.mkdir(parents=True, exist_ok=True)
    raw_final: Optional[Path] = None
    vpk_path: Optional[Path] = None
    try:
        shutil.move(str(pfs_out), str(target))
        log(f"  ✓ 成品文件夹：{target}")

        if raw_temp is not None:
            raw_final = unique_path(target.parent / (target.name + "_ELF"))
            shutil.move(str(raw_temp), str(raw_final))
            log(f"  ✓ 明文 ELF 副本：{raw_final}")

        if options.make_vpk and candidate.content_type == "app":
            vpk_path = unique_path(target.parent / (target.name + ".vpk"))
            try:
                _make_vpk(target, vpk_path, log)
            except Exception as exc:
                warnings.append(f"VPK 生成失败：{exc}")
                log(f"  ! VPK 生成失败：{exc}")
                remove_path(vpk_path)
                vpk_path = None
    except Exception:
        # Roll back anything this content unit already moved into the output dir.
        for partial in (vpk_path, raw_final, target):
            if partial is not None and partial.exists():
                remove_path(partial)
        raise

    return ItemResult(
        content_type=candidate.content_type,
        title_id=title_id,
        content_id=content_id,
        output_path=str(target),
        raw_elf_path=str(raw_final) if raw_final else None,
        self_total=stats["total"],
        self_rewritten=stats["rewritten"],
        self_skipped=stats["skipped"],
        self_failed=stats["failed"],
        auth_patched=stats["auth_patched"],
        unity_detected=stats["unity_detected"],
        vpk_path=str(vpk_path) if vpk_path else None,
        warnings=warnings,
    )


def decrypt_package(
    pkg_path: str | Path,
    zrif: str,
    out_root: str | Path,
    options: Optional[Options] = None,
    log: Optional[LogFn] = None,
) -> list[ItemResult]:
    """Decrypt one PS Vita PKG using a user supplied zRIF.

    Returns one ItemResult per content unit found in the PKG (normally exactly one).
    Raises JobError with a readable message on failure.
    """
    log = log or (lambda _message: None)
    options = options or Options()
    pkg_path = Path(pkg_path).expanduser().resolve()
    out_root = Path(out_root).expanduser().resolve()
    zrif_clean = "".join((zrif or "").split())

    if not pkg_path.is_file():
        raise JobError(f"找不到 PKG 文件：{pkg_path}")
    if pkg_path.stat().st_size == 0:
        raise JobError("PKG 文件是空的。")
    if not zrif_clean:
        raise JobError("请输入 zRIF 密钥。")
    rif_raw = rif_from_zrif(zrif_clean)
    klicensee_from_rif(rif_raw)  # validate early

    for name in TOOL_NAMES:
        tool_path(name)

    out_root.mkdir(parents=True, exist_ok=True)
    # Third-party tools may be ANSI-only for paths; use the output volume when
    # its path is ASCII, otherwise fall back to the (normally ASCII) system temp.
    work_base = out_root if str(out_root).isascii() else Path(tempfile.gettempdir())
    workdir = Path(tempfile.mkdtemp(prefix=".vitapkg_tmp_" if work_base == out_root else "vitapkg_", dir=str(work_base)))
    tool_workdir = Path(_win_short_path(workdir))
    extract_dir = workdir / "extract"
    extract_dir.mkdir(parents=True, exist_ok=True)
    tool_extract_dir = tool_workdir / "extract"

    moved_outputs: list[Path] = []
    started = time.time()
    try:
        log(f"工作目录：{workdir}")
        log("阶段 1/4：解包 PKG（pkg2zip）+ 生成 work.bin ...")
        staged_pkg = _stage_pkg(pkg_path, workdir, tool_workdir, log)
        pkg2zip = tool_path("pkg2zip.exe")
        rc, out = run_tool([pkg2zip, "-x", staged_pkg, zrif_clean], cwd=tool_extract_dir)
        formatted = _format_output_for_log(out)
        if formatted:
            for line in formatted.splitlines():
                log("  " + line)
        candidates = discover_contents(extract_dir)
        if not candidates:
            detail = _tail(out)
            raise JobError(
                "pkg2zip 解包失败：没有生成 PS Vita 的 app/patch/addcont 目录。"
                "请检查 PKG 是否完整、zRIF 是否与该 PKG 匹配。"
                + (f"\n\n工具输出：\n{detail}" if detail else "")
            )
        app_candidate = next((c for c in candidates if c.content_type == "app"), None)
        if app_candidate is not None:
            work_bin = app_candidate.path / "sce_sys" / "package" / "work.bin"
            if work_bin.is_file():
                log(f"  ✓ pkg2zip 完成，已生成 sce_sys/package/work.bin")
            else:
                log("  ! pkg2zip 未生成 work.bin，将直接使用 zRIF 解出的 klicensee")
        else:
            log("  ✓ pkg2zip 完成（未发现主程序 app 目录，按补丁/DLC 处理）")

        results: list[ItemResult] = []
        for idx, candidate in enumerate(candidates, start=1):
            log(f"\n===== 处理内容 {idx}/{len(candidates)} =====")
            result = _process_candidate(
                workdir,
                tool_workdir,
                candidate,
                idx,
                out_root,
                zrif_clean,
                rif_raw,
                options,
                log,
            )
            results.append(result)
            moved_outputs.append(Path(result.output_path))
            if result.raw_elf_path:
                moved_outputs.append(Path(result.raw_elf_path))
            if result.vpk_path:
                moved_outputs.append(Path(result.vpk_path))

        elapsed = time.time() - started
        log(f"\n全部完成，用时 {elapsed:.1f} 秒。")
        for result in results:
            log(
                f"结果：{result.output_path}    扫描 SELF {result.self_total} 个，"
                f"重签 {result.self_rewritten} 个，跳过 {result.self_skipped} 个，失败 {result.self_failed} 个"
            )
            for warning in result.warnings:
                log("  ! " + warning)
        return results
    except Exception:
        # Do not leave half-finished deliverables behind.
        for path in moved_outputs:
            remove_path(path)
        raise
    finally:
        remove_path(workdir)
