"""Entry point for VitaPKGDecryptor (GUI by default, headless self-test optional)."""

from __future__ import annotations

import sys


def main() -> int:
    if "--selftest" in sys.argv:
        try:
            from app.selftest import run_selftest

            index = sys.argv.index("--selftest")
            if index + 1 >= len(sys.argv):
                return 2
            return run_selftest(sys.argv[index + 1])
        except Exception:
            return 3
    from app.gui import run_gui

    return run_gui()


if __name__ == "__main__":
    raise SystemExit(main())
