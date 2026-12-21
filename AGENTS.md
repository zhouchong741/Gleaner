# 拾题 Gleaner · Windows 开发与验收

这是从 macOS 版扩展到 Windows 的同一款桌面应用。目标平台为 Windows 11 x64。优先保持两端的操作流程、资料格式和业务结果一致，保护现有 Mac 版和用户资料。使用中文与用户沟通。

## 接手时先做什么

1. 在仓库根目录检查分支、工作区和当前提交。阅读 [Windows 开发说明](windows/README.md) 和 [双平台 CI](.github/workflows/desktop.yml)。[根目录 README](README.md) 的主体是 Mac 使用说明。
2. 用户要求「接手并运行」或「编译测试」时，按下文检查环境、补齐缺失依赖、构建、跑离线与桌面自检，再打开模拟版供用户试用。无需用户复述项目历史。若只要求分析，保持只读。
3. 先让无硬件流程跑通。真实扫描、物理打印、付费 AI、云端账号与跨机恢复按用户要求单独验收。不要将模拟结果当作实机结论。

~~~powershell
git rev-parse --show-toplevel
git branch --show-current
git status --short --branch
git log -1 --oneline
~~~

### 分支和更新

- Windows 在 `codex/windows-support` 开发。`main` 是 Mac 正式版。Mac 端负责把已发布的主线改动同步进 Windows 分支。Windows 电脑只需普通克隆，无需复制 Mac 的 Worktree、Git 钩子或本机配置。
- 新电脑尚未克隆时，在父目录执行下列命令。已经打开项目就跳过这一步。

~~~powershell
git clone --single-branch --branch codex/windows-support https://github.com/zhouchong741/Gleaner.git
cd Gleaner
~~~

已有 Windows 仓库需要更新时，先检查本地修改。如果当初只克隆了 `main`，用 `git config --get-all remote.origin.fetch` 核对抓取范围。仅当范围只包含 `main` 时，先执行一次 `git remote set-branches --add origin codex/windows-support`。工作区干净后再更新。

~~~powershell
git fetch origin
if ($LASTEXITCODE -ne 0) { throw 'Fetch failed' }
git switch codex/windows-support
if ($LASTEXITCODE -ne 0 -or (git branch --show-current) -ne 'codex/windows-support') { throw 'Check branch' }
git pull --ff-only origin codex/windows-support
~~~

遇到未提交改动、历史分叉或冲突，保留现场并说明涉及的文件。不要强制推送、重置或清理用户工作区。Windows 调试期间不向 `main` 提交或合并。

## 首次构建与运行

在 Windows 上使用 64 位 PowerShell 和本地可写的短路径。首次安装需要联网。先检查 `git --version`、`dotnet --list-sdks`、`uv --version` 和已安装的运行库。需要 **.NET 10 SDK x64**、VC++ x64 运行库及 WebView2 Evergreen Runtime。仅执行缺失项的安装命令，完成后重新打开 PowerShell，回到仓库根目录。

~~~powershell
winget install -e --id Git.Git
winget install -e --id Microsoft.DotNet.SDK.10
winget install -e --id astral-sh.uv
winget install -e --id Microsoft.VCRedist.2015+.x64
winget install -e --id Microsoft.EdgeWebView2Runtime
~~~

首次按顺序执行。每步成功后再继续，失败时先定位该步骤的首个错误。

~~~powershell
.\windows\setup.ps1
.\windows\build.ps1
.\windows\test.ps1 -NoBuild -Desktop
.\windows\run-mock.ps1 -NoBuild
~~~

- `setup.ps1` 通过 uv 管理 CPython 3.12，按 [依赖锁文件](windows/requirements.lock) 同步到 `windows\.venv`，下载并校验 Restic，还原两个 .NET 项目。不要向系统 Python 安装项目依赖。依赖变更后重新运行此脚本。
- `build.ps1` 生成 `output\windows-x64\Gleaner.exe` 和配套目录。源码或资源变更后重新构建。`-NoBuild` 只使用上一次的构建，直接改输出目录不会更新源码。
- `test.ps1 -NoBuild -Desktop` 先运行平台、AI 和共享业务测试，再在临时资料库中打开 WPF/WebView2，模拟扫描两页、执行离线 OCR、恢复整卷样题、切换页面、保存并退出。无交互桌面时运行 `.\windows\test.ps1 -NoBuild`，注明桌面自检未执行。
- `run-mock.ps1` 打开「拾题 · 模拟测试」。关闭按钮和 Ctrl+W 会保存并最小化。重建或运行桌面自检前，用 Ctrl+Q 确认退出已有窗口。

若构建成功但无法启动，先检查 WebView2 和 VC++ x64，再用桌面自检复现。若启动后看不到刚改的界面或脚本，检查当前提交、构建时间和资源清单。若 Restic 校验失败，核实下载来源与文件完整性，保留校验步骤。

### 普通模式与分发

按任务选择命令。普通模式不接扫描仪也能导入图片和 PDF。打包前先退出应用。

~~~powershell
.\windows\run.ps1 -NoBuild
.\windows\package.ps1 -NoBuild
~~~

当前交付物为未签名的便携开发包 `output\Gleaner-windows-x64.zip`，打包脚本输出 SHA-256。目标机安装 VC++ x64 和 WebView2 后，将 ZIP 完整解压到独立目录，运行 `Gleaner.exe`。保留同级运行时和资源。无需安装开发 SDK 或 Python。当前没有 MSI 安装向导。若校验提示构建目录被修改，先保留该目录并检查额外文件，再重新构建。

## 代码从哪里看

| 功能 | 入口和职责 |
|---|---|
| 桌面与本机服务 | [Program.cs](windows/Desktop/Program.cs) 创建 WPF 窗口和 WebView2。[Backend.cs](windows/Desktop/Backend.cs) 启动独立 Python 服务，通过继承管道交换启动信息及凭据。[server.py](shiti/server.py) 只监听本机回环地址。 |
| 共用界面与业务 | [desktop.js](shiti/desktop.js) 统一两端原生消息入口。[live.js](shiti/live.js) 管理试卷、设备状态与任务。[engine.py](shiti/engine.py) 负责采集、裁切、识别及保存。[ai](ai/) 和 [shiti](shiti/) 共同处理识别、校对、错题、组卷和排版。 |
| 扫描仪 | `shiti/engine.py` 的 `capture_command()` 选择 [WIA 组件](windows/Capture/Program.cs)、[TWAIN 组件](windows/workers/twain_capture.py) 或 [模拟设备](windows/workers/mock_capture.py)。Mac 入口为 [capture.m](shiti/capture.m)。 |
| OCR 与输出 | Windows 使用 [PP-OCR](windows/workers/ocr.py)，Mac 使用 [Apple Vision](ai/vision.swift)。保持 [analyze.py](ai/analyze.py) 所需的文字行及图像像素坐标。练习卷共用 [SVG 排版](shiti/print-native.js)，Windows 由 [Printing.cs](windows/Desktop/Printing.cs) 打印，[documents.py](windows/workers/documents.py) 处理原卷图片、PDF 导出和校验。 |
| 资料与备份 | [platform_io.py](shiti/platform_io.py) 处理平台权限、锁、进程和管道。[storage.py](windows/workers/storage.py) 负责 Windows 资料迁移。[backup.py](shiti/backup.py) 管理备份恢复。`cloud/` 为独立服务端，桌面离线调试无需部署。 |

### 修改约定

- 先复现再修复，为修复补对应的回归用例。Windows 专属问题优先在 `windows/` 内处理。共用逻辑只维护一份，平台差异放在适配层。保留 `shiti/launcher/` 的 Mac 行为、现有数据兼容性和原件恢复能力。
- 新增共享运行文件时更新 [资源清单](shiti/launcher/resources.txt)，两端都使用这份清单。新增 Windows 工作组件时检查 [stage.py](windows/stage.py) 的打包清单。修改 Python 依赖时同步维护 `windows/requirements.txt` 和 `windows/requirements.lock`。不要依赖开发机上恰好存在的文件。
- 只使用合成样张或脱敏副本。模拟库位于 `%LOCALAPPDATA%\Gleaner\QA\Library`，普通模式默认库位于 `%LOCALAPPDATA%\Gleaner\Library`。真实资料库不得放进构建目录。保持 Windows DPAPI 凭据与资料分离，不提交试卷、数据库、密钥、会话地址、原始日志和生成物。

## 验收顺序

### 无硬件回归

1. 在「模拟设备」菜单分别测试 USB、局域网、断开、占用、超时、中断、损坏图片及无百分比。检查设备选择、状态灯、进度、失败提示和未完成扫描恢复。
2. 新建数学试卷，扫描并追加第二页。检查页序、红笔保留、实际本地 OCR 与裁切。在自动裁切成功的模拟数学卷上确认使用本机结果恢复排版，每页应有 7 道离线样题。测试校对、收录、错题本、组卷、预览和 PDF 导出。样题结果不代表在线 AI 效果。
3. 另用脱敏图片和原版 PDF 测试导入、旋转、重新裁剪、关联、删除恢复、关闭重开和保存。模拟模式不读取正式密钥或云端账号，直接打印仍会调用系统打印机。

### Windows 实机扫描与打印

先安装匹配的厂商 x64 扫描驱动，确认系统识别设备。默认使用 Windows.Devices.Scanners / WIA。先枚举，再使用列表返回的目标 `id` 检测参数。前两步不会采集图片。AI 在非交互终端中可直接把已确认的目标 ID 赋给变量，跳过 `Read-Host`。多台设备时不要猜测目标。

~~~powershell
.\windows\scanner-test.ps1
$id = Read-Host 'Scanner id'
.\windows\scanner-test.ps1 -Id $id
~~~

用户要求实扫且平板已放好脱敏样张时，在同一 PowerShell 会话执行。`-Scan` 会实际扫描一页，原件在 `output\scanner-test` 的独立子目录中。

~~~powershell
.\windows\scanner-test.ps1 -Id $id -Scan
~~~

如需 TWAIN，确认已安装 64 位 DSM 和匹配的数据源。先退出普通窗口，使用以下命令重新枚举及检测。TWAIN 实扫时在检测命令后加 `-Scan`。禁止复用 WIA 的设备 ID，采集失败后不要自动换驱动重扫。

~~~powershell
.\windows\scanner-test.ps1 -Twain
$twainId = Read-Host 'TWAIN id'
.\windows\scanner-test.ps1 -Twain -Id $twainId
.\windows\run.ps1 -NoBuild -Twain
~~~

- 同一台设备分别测试 USB 和局域网，检查首选设备、拔插、重连、占用和异常恢复。列表缓存 30 秒，手动刷新绕过缓存。成功绿点不随缓存到期消失，设备移除、切换或检测失败时更新。TWAIN 可手动刷新。
- 对照 Mac 的同一份纸样验证单页彩色平板、优先 300 dpi、实际 DPI、整页边缘、方向、红笔、连续追加及 OCR 定位。驱动未给出百分比时只显示阶段。打印另查 A4 页数、边距、中文字体、裁切和实物输出。

## 提交与交接

修改后运行相关回归，检查 `git diff --check`、`git status --short` 和暂存差异。只提交本次任务文件。推送前再次确认分支，使用 `git push origin HEAD:refs/heads/codex/windows-support`。跟踪 GitHub Actions 中该提交的 Windows 和 macOS 两个任务。CI 不会发布安装包，也不验证真实设备。

交接时用中文列出分支、提交、产物路径、实际执行的测试、失败或跳过的项目。真机问题补充系统和驱动版本、型号、连接方式、后端、复现步骤及脱敏错误。明确哪些步骤仍需要真实设备或测试账号。
