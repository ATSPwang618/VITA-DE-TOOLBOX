from __future__ import annotations

import base64
import struct
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import core
from app.selftest import _build_test_sfo, _check_self_header_patch, _check_sfo_patch, _check_zrif_roundtrip
from app.vendor import keyflate


class ZrifTests(unittest.TestCase):
    def test_roundtrip(self):
        result = _check_zrif_roundtrip()
        self.assertTrue(result["ok"])

    def test_invalid_zrif_rejected(self):
        with self.assertRaises(core.JobError):
            core.rif_from_zrif("not a valid zrif !!!")
        with self.assertRaises(core.JobError):
            core.rif_from_zrif("   ")

    def test_klicensee_hex(self):
        rif = bytearray(512)
        rif[0x50:0x60] = bytes.fromhex("00112233445566778899AABBCCDDEEFF")
        self.assertEqual(core.klicensee_from_rif(bytes(rif)), "00112233445566778899AABBCCDDEEFF")


class SfoTests(unittest.TestCase):
    def test_patch_attribute(self):
        result = _check_sfo_patch()
        self.assertTrue(result["ok"])
        self.assertEqual(result["attribute_after"], hex(0x00000400 & ~1024))

    def test_parse_content_id(self):
        values = core.parse_sfo(_build_test_sfo())
        self.assertEqual(
            core.sfo_string(values, "CONTENT_ID"), "UP0001-PCSB00000_00-TEST000000000000"
        )
        self.assertEqual(core.title_id_from_content_id("UP0001-PCSB00000_00-X"), "PCSB00000")

    def test_invalid_sfo_rejected(self):
        with self.assertRaises(core.JobError):
            core.parse_sfo(b"not an sfo file")


class SelfHeaderTests(unittest.TestCase):
    def test_header_carry_over(self):
        result = _check_self_header_patch()
        self.assertTrue(result["ok"])
        self.assertTrue(result["header_info"]["npdrm_header_restored"])
        self.assertTrue(result["header_info"]["boot_params_restored"])


class DiscoveryTests(unittest.TestCase):
    def test_find_self_files_scans_magic_not_extension(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "sce_module").mkdir()
            (root / "data").mkdir()
            (root / "eboot.bin").write_bytes(core.SELF_MAGIC + b"x")
            (root / "sce_module" / "libfoo.suprx").write_bytes(core.SELF_MAGIC + b"x")
            (root / "sce_module" / "plain.suprx").write_bytes(core.ELF_MAGIC + b"x")
            (root / "data" / "no_extension_self").write_bytes(core.SELF_MAGIC + b"x")
            (root / "data" / "movie.bin").write_bytes(b"\x00" * 32)
            (root / "readme.txt").write_text("hello")
            found = core.find_self_files(root)
            rels = [p.relative_to(root).as_posix() for p in found]
            self.assertEqual(rels[0], "eboot.bin")
            self.assertIn("sce_module/libfoo.suprx", rels)
            self.assertIn("data/no_extension_self", rels)
            self.assertNotIn("sce_module/plain.suprx", rels)
            self.assertNotIn("data/movie.bin", rels)
            self.assertEqual(len(rels), 3)

    def test_discover_contents(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "app" / "PCSB00001").mkdir(parents=True)
            (root / "patch" / "PCSB00001").mkdir(parents=True)
            (root / "addcont" / "PCSB00001" / "DLC001").mkdir(parents=True)
            found = core.discover_contents(root)
            kinds = sorted((c.content_type, c.title_id, c.dlc_id) for c in found)
            self.assertEqual(
                kinds,
                [
                    ("addcont", "PCSB00001", "DLC001"),
                    ("app", "PCSB00001", None),
                    ("patch", "PCSB00001", None),
                ],
            )

    def test_unique_path(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            base = root / "PCSB00001"
            self.assertEqual(core.unique_path(base), base)
            base.mkdir()
            self.assertEqual(core.unique_path(base).name, "PCSB00001_dec")
            (root / "PCSB00001_dec").mkdir()
            self.assertEqual(core.unique_path(base).name, "PCSB00001_dec2")

    def test_contains_ascii_chunk_boundary(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "big.elf"
            filler = b"A" * (1024 * 1024 - 5)
            path.write_bytes(filler + b"UnityPlayer" + b"B" * 100)
            self.assertTrue(core.contains_ascii(path, b"UnityPlayer"))
            path.write_bytes(b"C" * 2000)
            self.assertFalse(core.contains_ascii(path, b"UnityPlayer"))


class ResourceTests(unittest.TestCase):
    def test_resources_exist(self):
        for name in core.TOOL_NAMES:
            self.assertTrue((PROJECT_ROOT / "resources" / name).is_file(), name)

    def test_tools_launch(self):
        checks = core.verify_tools()
        for name, info in checks.items():
            self.assertTrue(info.get("exists"), name)
            self.assertTrue(info.get("launch_ok"), f"{name}: {info}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
