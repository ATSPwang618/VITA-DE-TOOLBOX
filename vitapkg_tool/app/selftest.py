"""Headless self-test used to verify a packaged build and unit-test helpers."""

from __future__ import annotations

import base64
import json
import struct
import tempfile
import traceback
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from . import core
from .vendor import keyflate


def _build_test_sfo() -> bytes:
    keys = b"ATTRIBUTE\x00CONTENT_ID\x00"
    key_table = 20 + 2 * 16
    data_table = key_table + len(keys)
    content = b"UP0001-PCSB00000_00-TEST000000000000"
    attr = (0x00000400).to_bytes(4, "big")  # upgradable bit set
    data = bytearray()
    attr_off = 0
    data += attr
    cid_off = len(data)
    data += content + b"\x00"
    header = b"\x00PSF" + struct.pack("<IIII", 0x00000101, key_table, data_table, 2)
    entry1 = struct.pack("<HHIII", 0, 0x0404, 4, 4, attr_off)
    entry2 = struct.pack("<HHIII", len(b"ATTRIBUTE\x00"), 0x0204, len(content) + 1, 0x40, cid_off)
    return header + entry1 + entry2 + keys + bytes(data)


def _check_zrif_roundtrip() -> dict:
    rif = bytearray(512)
    struct.pack_into(">HHHH", rif, 0, 1, 1, 1, 2)
    struct.pack_into("<Q", rif, 0x08, 0x0123456789ABCDEF)
    content_id = b"UP0001-PCSB00000_00-SELFTEST00000000"
    rif[0x10 : 0x10 + len(content_id)] = content_id
    key = bytes.fromhex("00112233445566778899AABBCCDDEEFF")
    rif[0x50:0x60] = key
    zrif = base64.b64encode(keyflate.deflate_key(bytes(rif))).decode("ascii").rstrip("=")
    decoded = core.rif_from_zrif(zrif)
    assert decoded == bytes(rif), "zRIF inflate mismatch"
    assert core.klicensee_from_rif(decoded) == key.hex().upper()
    return {"ok": True, "zrif_length": len(zrif)}


def _check_sfo_patch() -> dict:
    with tempfile.TemporaryDirectory(prefix="vitapkg_selftest_") as td:
        path = Path(td) / "param.sfo"
        path.write_bytes(_build_test_sfo())
        values = core.parse_sfo(path.read_bytes())
        assert core.sfo_string(values, "CONTENT_ID") == "UP0001-PCSB00000_00-TEST000000000000"
        before = int.from_bytes(values["ATTRIBUTE"][1], "big")
        assert before & 1024
        changed = core.patch_param_sfo(path)
        assert changed
        after = int.from_bytes(core.parse_sfo(path.read_bytes())["ATTRIBUTE"][1], "big")
        assert after == before & ~1024
        return {"ok": True, "attribute_before": hex(before), "attribute_after": hex(after)}


def _check_self_header_patch() -> dict:
    with tempfile.TemporaryDirectory(prefix="vitapkg_selftest_") as td:
        original = Path(td) / "original.bin"
        rebuilt = Path(td) / "rebuilt.bin"
        orig = bytearray(0x5000)
        orig[0:4] = core.SELF_MAGIC
        orig[0x80:0xA0] = bytes(range(0x20))
        npdrm_at = 0x120
        orig[npdrm_at : npdrm_at + 8] = core.NPDRM_MAGIC
        orig[npdrm_at + 0x18 : npdrm_at + 0x1C] = b"\x0D\x00\x00\x00"
        orig[npdrm_at + 0x40 : npdrm_at + 0x48] = b"NPDRAM!!"
        boot_at = 0x400
        orig[boot_at : boot_at + 8] = core.BOOT_PARAMS_MAGIC
        orig[boot_at + 0x20 : boot_at + 0x28] = b"BOOTDATA"
        original.write_bytes(bytes(orig))
        new = bytearray(0x8000)
        new[0:4] = core.SELF_MAGIC
        rebuilt.write_bytes(bytes(new))

        info = core.patch_fself_headers(
            original, rebuilt, force_authid=True, is_unity=False, is_eboot=True
        )
        patched = rebuilt.read_bytes()
        assert info["auth_patched"]
        assert patched[0x80:0x88] == bytes([0, 0, 0, 0, 0, 0, 0, 0x2F])
        assert patched[0x88:0xA0] == bytes(range(8, 0x20))
        assert patched[npdrm_at : npdrm_at + 0x18] == bytes(orig[npdrm_at : npdrm_at + 0x18])
        assert patched[npdrm_at + 0x18 : npdrm_at + 0x1C] == b"\x00\x00\x00\x00"
        assert patched[npdrm_at + 0x1C : npdrm_at + 0x110] == bytes(orig[npdrm_at + 0x1C : npdrm_at + 0x110])
        assert patched[boot_at : boot_at + 0x110] == bytes(orig[boot_at : boot_at + 0x110])

        # Non-eboot SELF must never get the Authority ID patch.
        rebuilt2 = Path(td) / "rebuilt2.bin"
        rebuilt2.write_bytes(bytes(new))
        info2 = core.patch_fself_headers(
            original, rebuilt2, force_authid=True, is_unity=True, is_eboot=False
        )
        patched2 = rebuilt2.read_bytes()
        assert not info2["auth_patched"]
        assert patched2[0x80:0xA0] == bytes(orig[0x80:0xA0])
        return {"ok": True, "header_info": info, "plugin_info": info2}


def run_selftest(output_path: str | Path) -> int:
    report: dict = {
        "app": core.APP_NAME,
        "version": __version__,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "frozen": bool(getattr(core.sys, "frozen", False)),
        "checks": {},
    }
    exit_code = 0
    try:
        tools = core.verify_tools()
        report["tools"] = tools
        all_tools_ok = all(item.get("launch_ok") for item in tools.values())
        report["checks"]["bundled_tools"] = {"ok": all_tools_ok, "details": tools}
        if not all_tools_ok:
            exit_code = 1
        for name, func in (
            ("zrif_roundtrip", _check_zrif_roundtrip),
            ("param_sfo_patch", _check_sfo_patch),
            ("self_header_patch", _check_self_header_patch),
        ):
            try:
                report["checks"][name] = func()
            except Exception as exc:  # keep reporting other checks
                report["checks"][name] = {
                    "ok": False,
                    "error": f"{type(exc).__name__}: {exc}",
                    "traceback": traceback.format_exc(),
                }
                exit_code = 1
    except Exception:
        report["fatal"] = traceback.format_exc()
        exit_code = 1
    report["success"] = exit_code == 0
    out = Path(output_path).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return exit_code
