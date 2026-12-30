# VITA-DE-TOOLBOX

### PS Vita PKG 解密工具 · VitaPKGDecryptor

把 **PS Vita `.pkg` + zRIF 密钥** 一键转换成 **VitaShell 可直接安装的文件夹格式游戏**（可选同时生成 VPK）。内置 `pkg2zip`、`psvpfsparser`、`self2elf`、`vita-make-fself`，无需安装 Python 或其他运行环境。

![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11%20x64-0078D4)
![Version](https://img.shields.io/badge/Version-1.0.0-2563EB)
![License](https://img.shields.io/badge/License-MIT-22C55E)
![Real Hardware](https://img.shields.io/badge/PS%20Vita-Real%20Hardware%20Verified-16A34A)

> ⚠️ 仅用于你本人合法购买或持有、且拥有有效授权的游戏。本工具不提供游戏、不提供 zRIF 密钥，也不能在没有有效授权的情况下解密。

---

## 界面预览

<p align="center">
  <img src="docs/screenshot.png" alt="VitaPKGDecryptor 图形界面截图" width="820">
</p>

<p align="center"><sub>示例截图：本地路径与 zRIF 密钥已脱敏；实际使用时填入你自己的 PKG 与密钥。</sub></p>

从截图可以看到界面分为几块：

| 区域 | 用途 |
|---|---|
| **PKG 文件** | 点击「浏览...」选择你的 `.pkg` 安装包。 |
| **zRIF 密钥** | 粘贴与该 PKG 对应的 zRIF 字符串；可以整段粘贴，工具会自动去掉多余空白/换行。 |
| **输出目录** | 选择成品放置位置；选择 PKG 后自动填入同目录下的 `Decrypted`。 |
| **解密选项** | 默认行为已经会自动处理全部 SELF/BIN/插件；下面几个复选框是可选增强功能，见[选项说明](#选项说明)。 |
| **处理进度 / 日志** | 实时显示 `pkg2zip` 解包、PFS 解密、逐个 SELF 重签等步骤；失败原因也会显示在这里。 |
| **开始解密 / 打开输出目录** | 解密过程中按钮变为「正在解密...」；完成后可一键打开输出目录。 |

---

## 功能亮点

- **一个 exe，开箱即用**：单文件 Windows 图形界面程序，内置全部解密与重签工具，无需安装 Python。
- **PKG + zRIF → 可安装文件夹**：输入 `.pkg` 与 zRIF，直接输出清理好 NPDRM 的 PS Vita 游戏文件夹，复制到实机用 VitaShell `Install folder` 即可安装。
- **默认解密全部 SELF，而不是只解 `eboot.bin`**：按 `SCE\0` 魔数扫描整个目录，自动处理：
  - `eboot.bin`、其他 `*.bin` 中的 SELF；
  - `*.suprx`、`*.skprx`、`*.prx`、`*.self` 等模块/插件；
  - 没有扩展名的 SELF。
- **每个 SELF 都完成安装化处理**：`NPDRM 解密 → ELF → vita-make-fself 重签为可启动 fSELF → 回写原 PIH/NPDRM/BootParams 头并将 DRM 类型清零`。
- **自动收尾**：修补 `param.sfo` 的 `ATTRIBUTE`（清除 upgradable 位）、删除 `clearsign`/`keystone`、处理试玩版 `retail/livearea`。
- **兼容性修补**：自动识别 Unity 游戏并修补 `eboot.bin` Authority ID；遇到启动崩溃的游戏可手动勾选强制修补。
- **可选功能**：额外导出明文 ELF（Mod/逆向用）、压缩 fSELF、生成 VPK、复制 `head.bin`。
- **安全输出**：成品按 `<TitleID>` 命名，若已存在同名目录会自动改用 `<TitleID>_dec`，不覆盖旧成品；临时文件用完自动清理。

---

## 下载

推荐直接下载 **单文件 exe**：

| 文件 | 说明 |
|---|---|
| [**VitaPKGDecryptor.exe**](https://github.com/ATSPwang618/VITA-DE-TOOLBOX/raw/main/release/VitaPKGDecryptor.exe) | Windows 10/11 x64 单文件图形界面版，约 11.2 MB |
| [**VitaPKGDecryptor-v1.0.0-win64.zip**](https://github.com/ATSPwang618/VITA-DE-TOOLBOX/raw/main/release/VitaPKGDecryptor-v1.0.0-win64.zip) | 完整发布包：exe + README + LICENSE + 第三方组件声明 |

**SHA-256**

```text
VitaPKGDecryptor.exe
3D67E27299F9FBDE12FB466B3A424E531329D30365001A32846D303F0B9C90C5

VitaPKGDecryptor-v1.0.0-win64.zip
C5F75C49027BF642AF587837A15AF704427F1C6C535FF32368050A252ACE8DE4
```

> 系统要求：Windows 10 / 11 x64。若极简系统提示缺少 DLL，请安装微软官方 **Visual C++ 2015–2022 x64 运行库**。实机安装需要已安装 HENkaku/Enso 自制系统的 PS Vita 与 VitaShell。

---

## PKG 查询/下载与 zRIF 查询

> 以下站点为第三方社区查询入口，与本项目无隶属关系。请仅查询、下载和转换你本人合法购买并拥有授权的游戏，并自行确认所在地区的法律法规与平台条款。

### 1. 查询 / 下载 PKG

- **地址 1（NoPayStation 搜索）**：<https://www.nopaystation.com/search?query=&platform=psv&category=game&limit=10&orderBy=completionDate&sort=DESC&missing=Show>
- **地址 2（PSVitaAlive）**：<https://vegettosan.github.io/PSVitaAlive/>

### 2. 根据 PKG 的 Title ID 查询 zRIF 代码

1. 先确认你的 PKG 对应的 **Title ID**（本工具解包日志里也会显示，例如 `PCSG00299`）。
2. 打开下面的 NoPayStation 搜索页面，在搜索框中输入该 Title ID 查询对应的游戏条目。
3. 在对应条目中查看并复制该游戏的 **zRIF** 代码，然后粘贴到本工具的「zRIF 密钥」输入框即可开始解密。

**游戏 zRIF 代码查询**：<https://www.nopaystation.com/search?query=&platform=psv&category=game&limit=10&orderBy=completionDate&sort=DESC&missing=Show>

---

## 快速开始

1. 运行 `VitaPKGDecryptor.exe`。
2. **PKG 文件** → 选择你的 `.pkg`。
3. **zRIF 密钥** → 粘贴与这个 PKG 对应的 zRIF。
4. **输出目录** → 确认成品位置（默认是 PKG 所在目录下的 `Decrypted`）。
5. 点击 **开始解密**，等待日志显示 `全部完成`。
6. 点击 **打开输出目录**，把生成的 `<TitleID>` 文件夹复制到 PS Vita 安装（见[安装成品](#安装成品)）。

### 用实机安装（默认输出，不含 `head.bin`）

1. 把 `<输出目录>/<TitleID>/` **整个文件夹**复制到 PS Vita（可以放 `ux0:` 根目录或任意位置，**不要**放进 `ux0:app`）。
2. 打开 **VitaShell**，选中该文件夹，按 **△ → More → Install folder**。
3. 接受扩展权限，等待安装完成即可从 LiveArea 启动。

其他输出方式：

- 勾选 **同时生成 VPK**：把 `<TitleID>.vpk` 复制到 PS Vita，用 VitaShell 直接选中安装。
- 勾选 **复制 head.bin**：可把成品文件夹放到 `ux0:app/<TitleID>`，回到 VitaShell 主界面按 **△ → Refresh LiveArea**。
- Patch 输出到 `<输出目录>/patch/<TitleID>/`，DLC 输出到 `<输出目录>/addcont/<TitleID>/<DLC ID>/`；它们不是独立安装包，需要按原版约定用 rePatch 或合并到主游戏。

---

## 选项说明

| 选项 | 默认 | 说明 |
|---|---|---|
| 额外导出明文 ELF 副本 | 关 | 把每个 SELF 解出的 `.elf` 另存到 `<TitleID>_ELF/`（例如 `eboot.bin.elf`、`sce_module/libfoo.suprx.elf`），便于 Mod/逆向；体积约多一份游戏大小。成品目录中始终仍是可启动的 fSELF。 |
| 压缩输出的 fSELF | 关 | 给 `vita-make-fself` 加 `-c`，成品更小；追求兼容性可保持关闭。 |
| 修补 eboot.bin 的 Authority ID | 关 | 将 `eboot.bin` 的 PIH Authority ID 改为通用 fSELF 值 `0x2F00000000000000`，启动崩溃时可尝试；Unity 游戏会自动识别并修补，不需要勾选。 |
| 同时生成 VPK | 关 | 在成品文件夹旁生成 `<TitleID>.vpk`，可直接用 VitaShell 安装；耗时更长。 |
| 复制 head.bin | 关 | 把原 `head.bin` 复制到成品的 `sce_sys/package/`，适用于直接拷入 `ux0:app` 后 Refresh LiveArea 的方式；默认不复制（VitaShell `Install folder` 流程期望没有它）。 |

---

## 工作原理

```text
PKG + zRIF
   │
   ├─ 1. psvdec keyflate 解析 zRIF → 取出 klicensee
   ├─ 2. pkg2zip -x 解包 PKG → NPDRM 文件夹（含 work.bin）
   ├─ 3. psvpfsparser -k 解密 PFS 文件系统 → 明文内容
   ├─ 4. 按 SCE\0 魔数扫描全部 SELF：
   │       self2elf → 明文 ELF → vita-make-fself → 回写头部/清 DRM
   ├─ 5. 修补 param.sfo、清理 clearsign/keystone、处理 livearea/head.bin
   └─ 6. 输出可安装文件夹（可选 VPK / ELF 副本）
```

---

## 验证情况

- ✅ **PS Vita 实机验证通过（2026-12-30）**：使用本工具解密 `PCSG00299`（《俺たちに翼はない》日版，官方 zRIF）并安装到实机，启动与运行正常，确认“真实加密 PKG → 全 SELF/插件重签 → 实机可安装运行”的完整链路可用。
- ✅ **真实 SELF 流程验证**：使用开源 homebrew VitaShell v2.02 的 `eboot.bin` 验证 `self2elf → 明文 ELF → vita-make-fself → 回写头部`，输出为有效 fSELF，NPDRM 头除 DRM 类型清零外完整保留，BootParams 保留。
- ✅ **自动化测试**：14 项测试通过（zRIF 编解码、SFO 修补、SELF 头部回写、无扩展名 SELF/插件扫描、GUI 错误流程、内置工具启动）。
- ✅ **打包自检**：`VitaPKGDecryptor.exe --selftest report.json` → 4 个内置工具均能启动，zRIF/SFO/头部回写检查全部通过。
- ✅ **文件完整性验证**：解密后的 `OP00.usm` 等媒体文件经 ffprobe/ffmpeg 检查可正常解码抽帧，并与独立 `pkg2zip + psvpfsparser` 基线输出哈希一致。
- ℹ️ 其他游戏标题尚未逐一实机验证，个别标题/DLC 可能存在兼容差异。

### Vita3K 模拟器提醒

同一份已验证可在实机运行的 `PCSG00299` 成品，在 Vita3K 中可以启动到 Logo/读档界面，但在打开 **MPEG-1 CRI USM 片头** `media/data/OP00.usm` 后会黑屏卡住（等待超过视频时长也不会继续）。该文件本身经 ffmpeg 抽帧确认正常，属于该版本模拟器的视频兼容问题，**不是解密损坏**。遇到模拟器黑屏/卡动画时，建议：

1. 用 ffmpeg 检查对应媒体文件是否能正常解码；
2. 换用其他 Vita3K 版本；
3. 以 PS Vita 实机结果为准，避免把模拟器兼容问题误判成解密失败。

---

## 已知限制与提示

- **仅支持 Windows x64**（发布的是 Windows exe，内部为 x64 工具）。
- **zRIF 必须与 PKG 匹配**；错误/缺失密钥会在 `pkg2zip` 解包或 PFS 解密阶段报错。
- 个别试玩版游戏需要额外 TrialPatch；少数游戏需要 Authority ID 修补或存在标题特定问题；失败时会显示日志，不会静默生成空成品。
- `right.suprx` 按 PSVitaNPDRMDecryptor 的兼容规则原样保留，不参与重签。
- 需要约游戏体积 **2–3 倍**的临时磁盘空间；解密完成后自动删除临时目录。
- 输出路径建议使用纯英文/ASCII；路径含中文时工具会自动切到系统临时目录并做硬链接/复制兼容处理。
- 非 SELF 的普通数据文件（图片、音频、普通 `.bin` 数据等）在 PFS 解密后本来就是明文，不会再有 NPDRM 步骤。
- 单文件 PyInstaller exe 首次启动会解压到临时目录，少数杀毒软件可能误报；请只从本仓库 Release 下载或自行构建。

---

## 仓库结构

```text
VITA-DE-TOOLBOX/
├─ README.md                     # 本文件：项目介绍、截图、下载与使用说明
├─ LICENSE                       # MIT License
├─ THIRD_PARTY_NOTICES.md        # 第三方组件与许可证说明
├─ docs/
│  └─ screenshot.png             # README 界面截图（已脱敏）
├─ release/
│  ├─ VitaPKGDecryptor.exe       # 单文件 Windows GUI
│  ├─ VitaPKGDecryptor-v1.0.0-win64.zip
│  ├─ README.md                  # 随发布包的使用说明
│  ├─ LICENSE
│  └─ THIRD_PARTY_NOTICES.md
└─ vitapkg_tool/                 # 完整源码与构建工程
   ├─ main.py                    # 入口（GUI / --selftest）
   ├─ app/
   │  ├─ core.py                 # 解密/重签核心流水线
   │  ├─ gui.py                  # Tkinter 图形界面
   │  ├─ selftest.py             # 自检
   │  └─ vendor/keyflate.py      # psvdec 的 zRIF 编解码组件
   ├─ resources/                 # 内置 pkg2zip / psvpfsparser / self2elf / vita-make-fself
   ├─ tests/                     # 单元测试 + GUI 冒烟测试
   ├─ assets/                    # 图标
   ├─ build.ps1                  # PyInstaller 一键打包脚本
   ├─ version_info.txt
   ├─ README.md                  # 更详细的开发/构建/验证说明
   ├─ LICENSE
   └─ THIRD_PARTY_NOTICES.md
```

---

## 从源码运行与构建

环境：Python 3.13（64 位）、PyInstaller 6.x。源码目录：`vitapkg_tool/`。

```powershell
cd vitapkg_tool

# 源码运行 GUI
python main.py

# 无界面自检（输出 JSON 报告）
python main.py --selftest report.json

# 运行测试
python -m unittest discover -s tests -v

# 重新打包单文件 exe 到仓库根目录 release/
.\build.ps1
```

`build.ps1` 会使用 `--onefile --windowed` 打包，并把 `README.md`、`LICENSE`、`THIRD_PARTY_NOTICES.md` 与 exe 放到 `release/`。更详细的实现说明、验证记录见 [`vitapkg_tool/README.md`](vitapkg_tool/README.md)。

---

## 第三方组件与致谢

本工具是对社区优秀开源成果的整合与 GUI 化封装：

- [lusid1/pkg2zip](https://github.com/lusid1/pkg2zip)（Public Domain）：PKG 解包与 `work.bin` 生成，`resources/pkg2zip.exe`。
- [rreha/psvdec](https://github.com/rreha/psvdec)（MIT）：`app/vendor/keyflate.py`（zRIF 编解码）以及 PKG → PFS → SELF 解密流程参考。
- [SuleMareVientu/PSVitaNPDRMDecryptor](https://github.com/SuleMareVientu/PSVitaNPDRMDecryptor)：`psvpfsparser.exe`、`self2elf.exe`、`vita-make-fself.exe`（来自其 Release 内置工具）以及 SELF 头部回写、SFO 修补、Unity/Authority ID、head.bin/VPK 等安装化流程参考。
- psvpfstools / sceutils 原作者：motoharu-gosuto、olebeck、Team Molecule、mathieulh、Yoti 等。
- 图标、GUI、界面文案、打包与说明：本项目（VITA-DE-TOOLBOX）。

详细许可证与二进制 SHA-256 见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 许可证

本项目自身源码与文档采用 [MIT License](LICENSE)。第三方组件遵循各自许可证。

## 免责声明

本工具仅供个人对**自己合法购买或持有**的游戏进行格式转换、备份、汉化/Mod 研究等用途。请遵守你所在地区的法律法规和游戏许可协议，不要使用来源不明的游戏、zRIF 或分发解密后的商业游戏内容。
