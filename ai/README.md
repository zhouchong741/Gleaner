# 拾题 · 单页试卷识别

在 Mac 的项目根目录执行 `python3 -B ai/launch.py`，选择一页彩色 TIFF、PNG 或 JPEG。先在系统预览里核对正文图片，检查卷头姓名、学校和侧边栏是否排除，题干和表格是否完整。若自动裁切有误，请取消，用预览另存一张只含试题的图片。

- **默认使用 DeepSeek**。核对正文后按回车选择 `deepseek-flash`，按用量计费。可在系统对话框中临时输入 API Key，或为启动进程设置 `DEEPSEEK_API_KEY`。启动器不会将密钥写入文件。
- 也可点击 OpenAI 使用本机已登录的 Codex CLI 和 `gpt-6-astra`。调用使用临时目录、只读模式，关闭模型的 shell、应用和插件能力。
- 选择服务后，程序仅向所选服务发送正文图片。按 Esc 取消，识别失败时不会自动切换到另一家服务。
- 本地需要 macOS Vision、Swift 编译器、Python 3、NumPy 和 Pillow。请在安装了这些依赖的环境中启动。
- 输出在 output/pages 的独立子目录中。正文、识别响应、题目坐标和校对文件都应按个人资料保管。浏览器编辑仅本次有效，确认后选「预览复习卷」再用打印窗口存成 PDF。

## 命令行

在项目根目录运行，使用包含 NumPy、Pillow 的 Python。每页使用新的输出目录。`prepare` 只做本机处理，对已经人工裁切的输入加 `--body` 可跳过自动裁切。

```sh
python3 ai/analyze.py prepare output/pages/test1 --input scan.tiff
open output/pages/test1/body.png
```

检查 `body.png` 后，执行一次 `recognize`。命令行默认使用 DeepSeek，从环境变量 `DEEPSEEK_API_KEY` 读取密钥。要使用 OpenAI，给命令加上 `--provider openai`。

```sh
python3 ai/analyze.py recognize output/pages/test1
```

`replay` 使用该服务的本地缓存重新执行本地识别校验和排版，不会再次请求云端或产生模型费用。程序核对正文文件 SHA-256，文件有变化时拒绝使用旧识别结果。

## 离线回放与测试

完成一次识别后，可在本机回放。使用 OpenAI 的响应时加上 `--provider openai`。

```sh
python3 ai/analyze.py replay output/pages/test1
python3 -m unittest discover -s ai
```

交叉笔画由本地算法计算。紫色表示云端和本地都有依据，橙色表示两者不一致、笔画交叉不清楚或模型提示存疑。未标红的错题仍可能漏选。错题依据为老师批改，不判定订正后的答案是否正确。

目前验证一页约 300 dpi 的中文数学题，支持文字填空、比较式和规则表格。重排根据识别出的结构绘制，仍需核对数字、单位、图表与选区边界。暂未覆盖复杂插图、跨页或 A3 拼接。

## 本地校正

- 以题号、行间留白和印刷笔画定位多行题。比较式按左右操作数匹配同一行的 OCR 文本。匹配不唯一时保留原来的框。
- 数字对唯一匹配、OCR 与原图印刷笔画共同支持时才自动更正加减号。其他冲突留在校对页的运算符核对记录。识别依据存在 review.json，原始云端响应留在 prediction.json。
