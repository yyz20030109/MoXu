<p align="center"><img src="web/logo.svg" alt="" width="60"></p>
<h1 align="center">墨序 · MoXu</h1>
<p align="center">把一叠双面扫描件，整理成按学号命名的 PDF 答题卡。</p>
<p align="center"><strong>中文</strong> · <a href="README.en.md">English</a> · <a href="docs/INSTALL.md">安装</a> · <a href="docs/GUIDE.md">使用教程</a> · <a href="LICENSE">MIT</a></p>

![墨序工作台，右侧为生成的数学练习答题卡](docs/workbench.png)

有时，老师收到的是一整张横向试卷，交给阅卷系统的却要是按题号排布的多页 PDF。墨序让你在原卷和目标模板上各画一个框，把这个对应关系用于整批试卷。公式、图形和涂改都来自框内的黑色像素，无需识别或重写答案。

- **按学号配对**　保留前导零，缺面或重复的学号单独列出。某一份缺页不会让后面的学生错位。
- **可视化模板**　把一张或两张扫描面中的作答区排入 1–12 页空白 PDF。每套模板最多 99 个区域，可另设学号栏，支持导入导出 JSON。
- **先看样卷**　确认第一份后再批量生成。支持暂停、继续、逐题对照、手工框选、设为空白、恢复自动裁剪、单份下载和 ZIP 打包。
- **本机运行**　浏览器只需连接这台电脑上的处理程序。无需账号、云端 OCR、外部模型或 API 密钥。

## 快速试用

从 [v0.2.0 Beta 下载页](https://github.com/yyz20030109/MoXu/releases/tag/v0.2.0) 选择适合自己的版本。

- **Windows 10 / 11（x64）**　[下载 Windows 免安装版](https://github.com/yyz20030109/MoXu/releases/download/v0.2.0/MoXu-0.2.0-Windows-x64.zip)，右键选择「全部解压」，双击文件夹里的 `MoXu.exe`。请保留同目录下的 `_internal` 文件夹。无需安装 Python，程序未经数字签名。
- **Apple 芯片 Mac，macOS 15 及以上**　下载 `MoXu-0.2.0-macOS-arm64.zip`，解压后双击 `启动墨序.command`。该离线包尚未通过 Apple 公证，详见[安装说明](docs/INSTALL.md)。
- **使用源码**　下载 `MoXu-0.2.0-source.zip` 并完整解压。先安装 **64 位 Python 3.12**，首次启动需要网络安装项目依赖。

| 系统 | 源码启动 |
| --- | --- |
| macOS | 双击 `启动墨序.command` |
| Windows | 双击 `启动墨序.bat` |
| Linux | 在项目目录执行 `sh ./启动墨序.sh` |

打开 [本机工作台](http://127.0.0.1:8797/)，点击 **用示例试卷体验**，再选 **确认样卷，生成全部 3 份**。第二份第 5 题故意留空，第三份第 8 题笔迹贴边。选择「优先复核」就能检查这两处。使用结束后在终端按 Ctrl+C 停止服务。

所有示例都由代码合成。查看 [演示原卷](assets/demo.zip)、[空白模板](assets/demo.pdf) 和 [位置配置](assets/demo.json)，或直接看下面的流程动画。

![示意动画演示第七题从合成扫描件到目标位置，以及靠近边框时的复核](docs/workflow.gif)

## 给自己的试卷做模板

进入 **模板工坊 → 新建模板**，选择空白 PDF 和一套参考扫描件。给每个作答区起名，在左侧框选笔迹，在右侧框选输出位置。蓝框和绿框上的相同编号代表同一道题。保存后，这套配置可以反复使用。

![模板工坊的双栏编辑器，左侧框选第七题，右侧选择 PDF 上的对应位置](docs/editor.png)

把同一学生的两张图片命名为 `00000001_1.png` 与 `00000001_2.png`。工作台接受多张 PNG、JPG 或单个普通 ZIP、RAR。RAR 读取依赖本机 libarchive。建议先用几份扫描件试跑，再处理全班。

## 使用边界

- 每人需提交两面，学号为 4–16 位数字。通用模板按文件名配对，无法判断背面是否被人为错命名。
- 适用于版式和扫描方向一致的平整试卷。通用模板按相对坐标裁取，无法自动校正透视、旋转或局部偏移。原卷中的题号、下划线如果落在框内也会保留。
- 原始黑白图保持二值笔迹。彩色、灰度和 JPG 会先转为黑白，请先检查细笔画。空白和贴边提示仅辅助排查，正式交付前请人工核对。
- 文件保存在当前用户的 `.moxu` 目录。请用「任务记录」管理副本，避免把学生材料带入代码仓库或公开问题报告。[本机数据说明](SECURITY.md)

## 开发与贡献

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python server.py --open
```

在 Windows 上把 `.venv/bin/python` 替换为 `.venv\Scripts\python.exe`。界面为原生 HTML、CSS 和 JavaScript，无前端构建步骤。

| 模块 | 职责 |
| --- | --- |
| `web/` | 工作台、模板工坊和逐题复核 |
| `intake.py` | 文件检查、解压、学号配对 |
| `profiles.py`、`layout.py` | 本机模板库、坐标校验、裁片提取、PDF 生成 |
| `jobs.py`、`server.py` | 任务队列、本机接口和下载 |
| `cards.py`、`fills.py`、`regions.py` | 旧八页专用版适配器，需要用户另备私有资源 |

欢迎用合成样例提交测试与改进。[参与贡献](CONTRIBUTING.md) · [变更记录](CHANGELOG.md) · [第三方组件](NOTICE.md)

墨序的原创代码和合成示例采用 [MIT 许可证](LICENSE)。用户导入的试卷和模板不随项目分发。
