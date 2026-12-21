# 拾题 Windows 开发版

首个目标是 Windows 11 x64，基于拾题 1.16.0。macOS 和 Windows 共用网页界面、Python 服务、资料格式、扫描流程、识别后处理、选题、排版和备份协议。Windows 使用 WPF 和 WebView2 承载界面，由 Windows 组件处理设备、本地 OCR、打印、文件选择和系统凭据。开发包未签名。扫描仪和打印机需要在目标机验收。

## 第一次运行

安装 Git、.NET 10 SDK x64、uv、Microsoft Visual C++ x64 运行库和 WebView2 Evergreen Runtime。命令行可用后，重新打开 PowerShell。建议使用较短的本地开发目录，如 D:\src。初次构建需要联网下载依赖。

~~~powershell
winget install -e --id Git.Git
winget install -e --id Microsoft.DotNet.SDK.10
winget install -e --id astral-sh.uv
winget install -e --id Microsoft.VCRedist.2015+.x64
winget install -e --id Microsoft.EdgeWebView2Runtime
~~~

~~~powershell
git clone --single-branch --branch codex/windows-support https://github.com/zhouchong741/Gleaner.git
cd Gleaner
.\windows\setup.ps1
.\windows\run-mock.ps1
~~~

setup 使用 uv 管理的 64 位 CPython 3.12 和项目专用环境，校验 Restic 下载包并还原 .NET 依赖。run-mock 首次构建后打开「拾题 · 模拟测试」。编译完成后可加 -NoBuild 直接启动上次构建。窗口关闭按钮或 Ctrl+W 会保存并最小化。Ctrl+Q 确认退出，待退出后再重建。若已有完整仓库，用 git fetch origin、git switch codex/windows-support 和 git pull --ff-only 更新。更新依赖后重新运行 setup.ps1，修改源码后重新构建。

## 不连接硬件进行测试

| 操作 | 检查内容 |
|---|---|
| 选择「模拟设备」菜单中的 USB、局域网、断开、占用、超时、中断、损坏图片和无百分比 | 查看设备名称、首选设备、状态灯、错误提示和恢复入口。驱动没有提供百分比时只显示阶段 |
| 进入「扫描试卷」，扫描两次并追加到同一份试卷 | 生成带红笔标记的本地样卷，经过实际 OCR、裁剪、保存、重开和页序检查 |
| 在模拟数学卷上确认「使用本机结果恢复排版」 | 读取同一份模拟题目数据，进入实际校对、收录和组卷流程。每页有 7 道加法题，无需 API Key |
| 导入脱敏试卷及原版 PDF 或图片 | 检查旋转、重新裁剪、匹配、校对、手工选题、错题本、组卷、练习预览和两种 PDF 导出 |
| 关闭再打开，检查多页及窄窗口 | 已保存编辑、当前试卷、删除及恢复、搜索和设置行为与 Mac 对照 |

模拟模式资料放在 %LOCALAPPDATA%\Gleaner\QA\Library。该模式不使用真实扫描仪、保存的密钥和云端账号，也不能切换到正式资料库。离线 OCR 正常执行。只有自动裁切成功的模拟数学卷附带离线识别样例，识别记录显示「离线模拟样题」，不会套用到导入的图片或重新裁剪后的不同正文。需要在线大模型的自动识别、账号登录、备份及跨机恢复应当用专门的测试账号和样本在普通模式另测。选择直接打印仍会调用系统打印机。

~~~powershell
# 先退出模拟窗口。以下命令在已构建后使用
.\windows\test.ps1 -NoBuild
.\windows\test.ps1 -NoBuild -Desktop
~~~

第一条运行离线平台、服务和共享业务测试。第二条还会在交互式桌面打开独立临时窗口，执行两页模拟扫描、OCR、恢复整卷样题、导航、保存和退出。无需扫描仪、打印机或真实凭据。测试失败时检查命令的报错。重新构建请去掉 -NoBuild。

## 真机和普通模式

先安装厂商提供的 Windows x64 扫描驱动，确认系统能识别对应的 USB 或网络设备。使用无个人信息的彩色样张。默认走 Windows.Devices.Scanners / WIA，只有明确指定 -Twain 才使用 64 位 TWAIN DSM 和同位数厂商数据源。两种方式独立选择，失败后不会自动换驱动重扫。

~~~powershell
.\windows\scanner-test.ps1
# 从列表复制目标 id
$id = Read-Host 'Scanner id'
.\windows\scanner-test.ps1 -Id $id
.\windows\scanner-test.ps1 -Id $id -Scan
.\windows\run.ps1 -NoBuild
~~~

只列设备和只检测参数均不执行采集。加 -Scan 才会扫描一页并将原件写到 output\scanner-test 的独立子目录。此目录已从 Git 排除，请自行清理测试原件。用相同纸张分别检查 USB 和局域网。测试连接变化、重新打开首选设备、占用、断线、进度、整页边缘、红笔颜色、方向、实际 DPI、连续追加和异常后恢复。普通模式也可不接扫描仪，直接测试文件导入和编辑。

~~~powershell
# 如需尝试 TWAIN，先退出普通模式并重新取对应的 id
.\windows\scanner-test.ps1 -Twain
$id = Read-Host 'TWAIN id'
.\windows\scanner-test.ps1 -Twain -Id $id
.\windows\scanner-test.ps1 -Twain -Id $id -Scan
.\windows\run.ps1 -NoBuild -Twain
~~~

当前目标是单页彩色平板扫描。WIA 优先 300 dpi，优先 TIFF，按设备能力选择受支持的格式和分辨率。连接方式不明时显示本机设备。TWAIN 数据源可能由厂商工具选择实际端口，使用手动刷新，不能保证热插拔通知。位深字段按导入的 8 位 RGB 通道记录。OCR 使用本地 PP-OCR，和 Mac 的 Apple Vision 可能存在识别框、文字和置信度差异。两端需以同一批纸张、选题位置、PDF 页数、边距和实物打印结果验收。

普通模式默认资料库为 %LOCALAPPDATA%\Gleaner\Library。API Key 和登录会话由当前 Windows 用户的 DPAPI 保护，保存在资料库外。备份恢复进入独立目录，先核对后切换。请不要同时读写同一共享目录。测试资料库切换、迁移和恢复时使用独立副本，勿将资料库放在构建目录内。

## 构建与分发

~~~powershell
.\windows\build.ps1
.\windows\package.ps1 -NoBuild
~~~

构建目录是 output\windows-x64，主程序为 Gleaner.exe。保留完整目录结构。打包得到 output\Gleaner-windows-x64.zip 和 SHA-256。已内置 .NET、Python、OCR 模型与 Restic，目标机仍需 WebView2、VC++ 运行库和所需设备驱动。构建目录发生额外改动时会拒绝覆盖或打包，先把原目录移到安全位置再构建。

- 共享文件由 [resources.txt](../shiti/launcher/resources.txt) 列出。共用功能优先改 shiti 和 ai，避免在壳层复制业务规则。
- [Desktop](Desktop) 负责窗口、菜单、保存与退出、目录、DPAPI、原卷导出和打印。[Capture](Capture) 隔离 Windows 设备访问。[workers](workers) 放置平台专用转换和测试组件。
- 服务只在本机回环地址启动。诊断问题时记录版本、型号、连接方式、驱动、步骤和出错阶段，避免提交原件、登录数据、会话地址和密钥。
