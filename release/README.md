# VitaPKGDecryptor（PS Vita PKG 解密工具）

一个面向玩家的 Windows 单文件图形界面工具：输入 **PKG 文件 + zRIF 密钥**，自动解包、解密，并输出可直接用 VitaShell 安装的 PS Vita 游戏文件夹（可选同时打包 VPK）。

> 仅用于你本人合法购买或持有、且拥有有效授权的游戏。工具不内置任何游戏、zRIF 或密钥。

## 功能

- 图形界面（Tkinter）单文件 exe，无需安装 Python 或 .NET（Windows 10/11 x64）。若极简系统缺少 VC++ 2015–2022 x64 运行库，请安装微软官方 Visual C++ Redistributable。
- 内部集成 [pkg2zip](https://github.com/lusid1/pkg2zip) 解包 PKG，并用 [psvdec](https://github.com/rreha/psvdec) 的 zRIF 解析组件与 psvpfstools 系 `psvpfsparser` 解密 PFS。
- **默认解密全部可执行文件与插件**：按 SCE 魔数扫描整个输出目录，而不是只看文件名或只解 `eboot.bin`。包括：
  - `eboot.bin` 和其他 `*.bin` 中的 SELF；
  - `*.suprx`、`*.skprx`、`*.prx`、`*.self` 等模块/插件；
  - 没有扩展名的 SELF。
- 每个 SELF 都执行：NPDRM 解密 → ELF → `vita-make-fself` 重签为可启动 fSELF → 回写原 PIH/NPDRM/BootParams 头，DRM 类型清零。
- 自动修补 `param.sfo` 的 `ATTRIBUTE`（清除 upgradable 位）、删除 `clearsign`/`keystone`、处理试玩版 `retail/livearea`。
- 自动识别 Unity 游戏并修补 `eboot.bin` 的 Authority ID；也可对所有 `eboot.bin` 强制修补（用于启动崩溃的游戏）。
- 可选：保留明文 ELF 副本、压缩 fSELF、生成 VPK、复制 `head.bin`。
- 输出成品目录默认按 `<TitleID>` 命名；若已存在同名目录则自动改用 `<TitleID>_dec`，不会覆盖旧成品。

## 使用方法

1. 运行 `VitaPKGDecryptor.exe`。
2. **PKG 文件**：选择你的 `.pkg`。
3. **zRIF 密钥**：粘贴与这个 PKG 对应的 zRIF 字符串（可含换行，工具会自动清理空白）。
4. **输出目录**：选择成品放置位置（选择 PKG 后会自动填入同目录下的 `Decrypted`）。
5. 按需勾选选项，点击 **开始解密**。
6. 完成后点击 **打开输出目录**，或按弹窗提示把成品装到 PS Vita。

## PKG 查询/下载与 zRIF 查询

> 以下站点为第三方社区查询入口，与本项目无隶属关系。请仅查询、下载和转换你本人合法购买并拥有授权的游戏，并自行确认所在地区的法律法规与平台条款。

### 查询 / 下载 PKG

- **地址 1（NoPayStation 搜索）**：<https://www.nopaystation.com/search?query=&platform=psv&category=game&limit=10&orderBy=completionDate&sort=DESC&missing=Show>
- **地址 2（PSVitaAlive）**：<https://vegettosan.github.io/PSVitaAlive/>

### 根据 PKG 的 Title ID 查询 zRIF 代码

1. 先确认你的 PKG 对应的 **Title ID**（本工具解包日志里也会显示，例如 `PCSG00299`）。
2. 打开下面的 NoPayStation 搜索页面，在搜索框中输入该 Title ID 查询对应的游戏条目。
3. 在对应条目中查看并复制该游戏的 **zRIF** 代码，然后粘贴到本工具的「zRIF 密钥」输入框即可开始解密。

**游戏 zRIF 代码查询**：<https://www.nopaystation.com/search?query=&platform=psv&category=game&limit=10&orderBy=completionDate&sort=DESC&missing=Show>

### 选项说明

| 选项 | 默认 | 说明 |
|---|---|---|
| 额外导出明文 ELF 副本 | 关 | 把每个 SELF 解出的 `.elf` 另存到 `<TitleID>_ELF/`（如 `eboot.bin.elf`、`sce_module/libfoo.suprx.elf`），便于 Mod/逆向；体积大约多一份游戏大小。成品目录中仍然始终是可启动的 fSELF。 |
| 压缩输出的 fSELF | 关 | 给 `vita-make-fself` 加 `-c`，体积更小；若想最大兼容性保持关闭。 |
| 修补 eboot.bin 的 Authority ID | 关 | 把 `eboot.bin` 的 PIH Authority ID 改为通用 fSELF 值 `0x2F00000000000000`。启动崩溃时可尝试勾选；Unity 游戏会自动识别并修补，无需勾选。 |
| 同时生成 VPK | 关 | 在成品文件夹旁生成 `<TitleID>.vpk`，复制到 PS Vita 后用 VitaShell 直接安装。耗时更长。 |
| 复制 head.bin | 关 | 把原 `head.bin` 复制到成品 `sce_sys/package/`。适用于直接拷入 `ux0:app` 后在 VitaShell 按 △ → Refresh LiveArea 的安装方式；默认不复制（VitaShell `Install folder` 流程期望没有它）。 |

## 成品怎么安装

需要 PS Vita 已安装 HENkaku/Enso 自制系统和 VitaShell。

- **默认（文件夹，不含 `head.bin`）**
  1. 把 `<输出目录>/<TitleID>/` 整个文件夹复制到 PS Vita（可以放 `ux0:` 根目录或任意位置，**不要**放进 `ux0:app`）。
  2. 打开 VitaShell，选中该文件夹，按 △ → `More` → `Install folder`。
  3. 接受扩展权限，等待安装完成。
- **勾选了“复制 head.bin”**
  - 可以把成品文件夹放到 `ux0:app/<TitleID>`，回到 VitaShell 主界面按 △ → `Refresh LiveArea`。
- **勾选了“同时生成 VPK”**
  - 把 `<TitleID>.vpk` 复制到 PS Vita，在 VitaShell 中选中它并安装。
- Patch 会输出到 `<输出目录>/patch/<TitleID>/`，DLC 输出到 `<输出目录>/addcont/<TitleID>/<DLC ID>/`；它们不是独立安装包，需要用 rePatch 或合并到主游戏（工具不负责安装插件）。

## 内部流程

1. **解析 zRIF**：使用 psvdec 的 `keyflate` 算法解出 512 字节 RIF，并校验 klicensee。
2. **解包**：`pkg2zip -x game.pkg <zRIF>` → 生成 `app/<TitleID>/`（以及可能的 `patch/`、`addcont/`），主程序目录包含 `sce_sys/package/work.bin`。
3. **PFS 解密**：`psvpfsparser -k <klicensee> -i <NPDRM目录> -o <明文目录>`。
4. **全 SELF 处理**：遍历输出目录，按文件头 `53 43 45 00`（`SCE\0`）识别所有 SELF：
   - `self2elf.exe <original> <temp.elf> <klicensee>` → 明文 ELF；
   - `vita-make-fself.exe [-c] <temp.elf> <temp.self>` → 可启动 fSELF；
   - Python 回写原 `eboot.bin` 的 PIH/NPDRM/BootParams，清除 DRM 类型，必要时修补 Authority ID；
   - 原子替换原文件。
5. **收尾**：修补 `param.sfo`、删除 `clearsign`/`keystone`、处理试玩版 livearea、按选项处理 `head.bin`/VPK，最后清理临时文件。

## 验证情况

- 14 个自动化测试通过：zRIF 编解码、SFO 修补、SELF 头部回写、目录扫描（含无扩展名 SELF/插件）、GUI 错误流程、内置工具启动。
- 打包后的 `VitaPKGDecryptor.exe --selftest report.json`：4 个内置工具启动正常，zRIF/SFO/头部回写自检全部通过。
- 用一个开源 homebrew 的真实 SELF（VitaShell v2.02 `eboot.bin`）验证了完整 `self2elf → 明文 ELF → vita-make-fself → 回写头部` 流程：输出仍为有效 `SCE\0` fSELF，NPDRM 头除 DRM 类型清零外完整保留，BootParams 保留，明文 ELF 魔数正确。
- **真实游戏实机验证（2026-12-30）**：用户使用本工具解密 `PCSG00299`（《俺たちに翼はない》日版，官方 zRIF）并把成品安装到 PS Vita 实机，启动与运行正常，确认“真实加密 PKG → 全 SELF 重签 → 实机可安装运行”链路可用。其他标题尚未逐一实机验证，具体游戏仍可能受标题兼容性影响。
- **Vita3K 模拟器实测注意**：同一份 `PCSG00299` 成品在 Vita3K 中可以启动到 Logo/读档界面，但打开 MPEG-1 CRI USM 片头 `media/data/OP00.usm` 后会黑屏卡住；解密出的 `OP00.usm` 经 ffprobe/ffmpeg 检查与抽帧均正常，且与独立 pkg2zip + psvpfsparser 基线输出哈希一致。这是该版本模拟器的视频兼容问题，不是解密损坏；遇到此类模拟器黑屏时请用实机或其他 Vita3K 版本交叉验证。

## 已知限制与提示

- **仅 Windows x64**（生成的是 Windows exe，内含 x64 工具）。
- **zRIF 必须与 PKG 匹配**，否则 pkg2zip 解包或 PFS 解密会失败；工具不能在没有有效授权的情况下解密。
- 个别试玩版游戏需要额外的 TrialPatch 插件；个别 Unity/启动崩溃游戏需要勾选 Authority ID 修补；部分游戏/DLC 可能因 psvpfsparser 或原数据问题失败，README 中会明确报错而不是静默成功。
- Vita3K 等模拟器的兼容性不等同于实机：成品在模拟器里黑屏/卡片头时，先用 ffmpeg 检查对应媒体文件、再用实机或其他模拟器版本验证，避免把模拟器问题误判为解密失败。
- `right.suprx` 按 PSVitaNPDRMDecryptor 的兼容规则原样保留，不参与重签。
- 需要至少约游戏体积 2–3 倍的临时磁盘空间（解包目录 + 明文目录 + 临时 ELF/fSELF）。解密完成后临时目录会自动删除。
- 输出路径建议使用纯英文/ASCII。若输出路径含中文，内部工作目录会自动切到系统临时目录；若 PKG 路径含中文则自动用硬链接/复制转换，避免第三方命令行工具路径编码问题。
- 单文件 PyInstaller exe 首次启动会解压到系统临时目录，Windows Defender 等安全软件偶尔可能误报。请只从可信来源获取/自行构建本工具。
- PFS 解密后的内容里，非 SELF 的普通数据文件（例如图片、音频、普通 `.bin` 数据）本来就已经是明文，没有额外的 NPDRM 步骤；工具对全部 SELF 可执行文件做 NPDRM 去保护与重签。

## 从源码运行 / 构建

源码位于本目录：`main.py`、`app/`、`resources/`。

```powershell
cd vitapkg_tool
python main.py                        # 源码运行 GUI
python main.py --selftest report.json # 无界面自检
python -m unittest discover -s tests -v
```

使用 PyInstaller 6.x 打包单文件无控制台 exe：

```powershell
.\build.ps1
```

或手动：

```powershell
python -m PyInstaller --noconfirm --clean --onefile --windowed `
  --name VitaPKGDecryptor --icon assets\app.ico --version-file version_info.txt `
  --add-data "resources;resources" --hidden-import app.selftest `
  --distpath ..\release --workpath build --specpath build main.py
```

> `--specpath build` 时，`--add-data`、`--icon`、`--version-file` 的相对路径会按 spec 文件所在目录解析；建议使用绝对路径（`build.ps1` 已处理）。

## 第三方组件与致谢

- [lusid1/pkg2zip](https://github.com/lusid1/pkg2zip) v2.6（Public Domain）：`resources/pkg2zip.exe`。
- [rreha/psvdec](https://github.com/rreha/psvdec)（MIT）：`app/vendor/keyflate.py`（zRIF 编解码）以及 PKG → PFS → SELF 解密流程的参考实现。
- [SuleMareVientu/PSVitaNPDRMDecryptor](https://github.com/SuleMareVientu/PSVitaNPDRMDecryptor)：`resources/psvpfsparser.exe`、`resources/self2elf.exe`、`resources/vita-make-fself.exe`（均来自其 Release 内置工具），以及 SELF 头部回写、SFO 修补、Unity/Authority ID 处理、head.bin/VPK 等安装化流程的参考实现。
- psvpfstools / sceutils 原作者：motoharu-gosuto、olebeck、Team Molecule、mathieulh、Yoti 等。

详见 `THIRD_PARTY_NOTICES.md`。本工具自身的 Python 代码与 UI 采用 MIT License（见 `LICENSE`）。
