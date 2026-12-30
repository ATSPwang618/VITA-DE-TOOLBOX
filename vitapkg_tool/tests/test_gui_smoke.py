"""Headless GUI smoke test: drives the worker/queue path with an invalid PKG."""

from __future__ import annotations

import base64
import struct
import sys
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import gui
from app.selftest import _check_zrif_roundtrip
from app.vendor import keyflate


def _fake_zrif() -> str:
    rif = bytearray(512)
    struct.pack_into(">HHHH", rif, 0, 1, 1, 1, 2)
    struct.pack_into("<Q", rif, 0x08, 0x0123456789ABCDEF)
    cid = b"UP0001-PCSB00000_00-GUISMOKE00000000"
    rif[0x10 : 0x10 + len(cid)] = cid
    rif[0x50:0x60] = bytes.fromhex("00112233445566778899AABBCCDDEEFF")
    return base64.b64encode(keyflate.deflate_key(bytes(rif))).decode().rstrip("=")


class GuiSmokeTests(unittest.TestCase):
    def test_gui_error_flow_does_not_block_or_crash(self):
        _check_zrif_roundtrip()
        root = tk.Tk()
        root.withdraw()
        try:
            app = gui.App(root)
            errors: list[tuple] = []
            warnings: list[tuple] = []
            infos: list[tuple] = []
            with mock.patch.object(gui.messagebox, "showerror", side_effect=lambda *a, **k: errors.append(a)), \
                 mock.patch.object(gui.messagebox, "showwarning", side_effect=lambda *a, **k: warnings.append(a)), \
                 mock.patch.object(gui.messagebox, "showinfo", side_effect=lambda *a, **k: infos.append(a)):
                with tempfile.TemporaryDirectory(prefix="vitapkg_gui_smoke_") as td:
                    fake_pkg = Path(td) / "not-a-real.pkg"
                    fake_pkg.write_bytes(b"this is not a pkg file")
                    out_dir = Path(td) / "out"
                    app.pkg_var.set(str(fake_pkg))
                    app.zrif_var.set(_fake_zrif())
                    app.out_var.set(str(out_dir))
                    app._start_decrypt()
                    deadline = time.time() + 30
                    while (app.running or not app.queue.empty()) and time.time() < deadline:
                        root.update()
                        time.sleep(0.05)
                    root.update()
                    self.assertFalse(app.running, "worker did not finish in time")
                    self.assertTrue(errors, "expected an error messagebox in failure flow")
                    log_text = app.log_text.get("1.0", "end")
                    self.assertIn("解密失败", log_text)
                    self.assertEqual(app.status_var.get(), "解密失败")
                    self.assertFalse(app.keep_raw_var.get())
                    self.assertFalse(app.compress_var.get())
                    self.assertFalse(app.authid_var.get())
                    self.assertFalse(app.vpk_var.get())
                    self.assertFalse(app.headbin_var.get())
                    self.assertEqual(str(app.start_btn.cget("state")), "normal")
                    # no temp working dirs or partial outputs should remain
                    leftovers = list(out_dir.iterdir()) if out_dir.exists() else []
                    self.assertEqual(leftovers, [])
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main(verbosity=2)
