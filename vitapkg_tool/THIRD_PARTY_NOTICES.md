# Third-Party Notices

VitaPKGDecryptor is a wrapper/orchestration UI around several open-source community tools. It does not bundle any game, zRIF, or Sony firmware. The following components are included or referenced:

## pkg2zip v2.6
- Upstream: https://github.com/lusid1/pkg2zip (originally by mmozeiko)
- File: `resources/pkg2zip.exe` (downloaded unmodified from the official v2.6 release asset `pkg2zip.zip`)
- License: Public Domain / Unlicense (as stated by upstream README)
- SHA-256: `2E43BCF1A32DD2DB917C359BCB337FC44B9B13806319FC35B862902E7F7B2FC6`

## psvdec (rreha)
- Upstream: https://github.com/rreha/psvdec
- License: MIT (copy in `docs/LICENSE-psvdec.txt`)
- Files:
  - `app/vendor/keyflate.py` (vendored, unmodified) — zRIF deflate/inflate dictionary codec.
  - Pipeline design reference (PKG → PFS → SELF decryption).

## psvpfstools / sceutils
- psvpfsparser lineage: motoharu-gosuto/psvpfstools, olebeck/psvpfstools; credits also to Team Molecule (sceutils), mathieulh, Yoti.
- No separate license file was found in the upstream trees at time of writing; psvdec's MIT license and upstream documentation apply to its redistribution.

## PSVitaNPDRMDecryptor (SuleMareVientu)
- Upstream: https://github.com/SuleMareVientu/PSVitaNPDRMDecryptor
- Used as:
  - Source of bundled Windows x64 helper executables `resources/psvpfsparser.exe`, `resources/self2elf.exe` and `resources/vita-make-fself.exe` (unmodified from `PSVitaNPDRMDecryptor/bin/Release/bin/` in the repository).
  - Behavioral reference for SELF header carry-over, clearing DRM type at NPDRM header +0x18, optional Authority ID patch (`0x2F00000000000000`), Unity auto-patch, SFO ATTRIBUTE bit 1024 clearing, retail livearea promotion, clearsign/keystone removal, optional head.bin copy, optional VPK packaging and `right.suprx` skip.
- SHA-256:
  - `psvpfsparser.exe`: `EA96D2A307C55958F64B7C4CAEDDEBBA258CE5556627FA2BC96D189CD885044A`
  - `self2elf.exe`: `EA1F8AB1C09416CE501B11F4F98DB215D419868B1C39ECEC3D515CAFC0933C66`
  - `vita-make-fself.exe`: `1B7A10578A9651410236D9CEFE40221778348FC5E13A9E0F93C28D49658A9F45`
- The upstream repository does not ship a single top-level LICENSE file (README lists "Mixed"). The binaries are redistributed here for interoperability with the same community workflow; for commercial redistribution, review their provenance (sceutils / vita-toolchain) yourself.

## Python runtime / PyInstaller / Tcl-Tk
- The built executable bundles the Python runtime, Tcl/Tk and PyInstaller bootloader under their respective licenses (PSF License, Tcl/Tk BSD-style, PyInstaller GPL-with-exception for bootloader). These are build-time dependencies and are not part of the project's own MIT-licensed source.

## Test sample
- VitaShell v2.02 VPK (TheOfficialFloW/VitaShell) was downloaded only as an open-source test fixture to validate SELF→ELF→fSELF round-tripping. It is **not** included in the release executable or deliverables.
