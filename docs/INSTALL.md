# 墨序 MoXu 0.2.0

## 中文

### Windows 免安装版

适用于 Windows 10 / 11 的 x64 电脑。下载 [MoXu-0.2.0-Windows-x64.zip](https://github.com/yyz20030109/MoXu/releases/download/v0.2.0/MoXu-0.2.0-Windows-x64.zip)，右键选择「全部解压」，再双击解压目录内的 `MoXu.exe`。请保留同目录下的 `_internal` 文件夹，不要直接在压缩包中打开程序。无需安装 Python，也无需联网安装依赖。

启动后请保持控制台打开。浏览器没有自动打开时，访问 [本机工作台](http://127.0.0.1:8797/)。按 Ctrl+C 退出。建议使用本机 NTFS 磁盘。使用 ZIP、PNG 或 JPG 导入，RAR 如无法识别请先解压。

程序未签名。请从项目发布页下载，用 PowerShell 的 `Get-FileHash .\MoXu-0.2.0-Windows-x64.zip -Algorithm SHA256` 与同名的 `.sha256` 文件比对。请保留系统安全保护。

### Mac 离线版

需要 Apple 芯片的 Mac 和 macOS 15 或更新版本。完整解压 ZIP，保持 `bin` 文件夹与 `启动墨序.command` 在同一目录，双击该启动文件。无需另装 Python，无需联网。首次解包可能需要几秒钟。

公开离线包支持示例和自建模板，未包含 OpenCV。旧版八页专用模板及其历史任务需要使用源码版和另备的私有资源打开。

这是本地构建的命令行程序，未做 Apple 公证。如系统提示无法验证来源，请先核对文件来源和校验值，不要关闭系统安全保护。若解压工具丢失了执行权限，请用 macOS 自带的归档实用工具重新解压。

### 源码版

先装 64 位 Python 3.12，Linux 还需系统提供 `venv`。Windows 安装时启用 Python 启动器或加入 PATH。完整解压到可写目录，按系统选择文件。

| 系统 | 启动方式 |
| --- | --- |
| macOS | 双击 `启动墨序.command` |
| Windows | 双击 `启动墨序.bat` |
| Linux | 在项目目录执行 `sh ./启动墨序.sh` |

首次运行或依赖版本变更时需联网。启动器会在项目的 `.venv` 内安装依赖，不向系统 Python 安装包。已配好依赖后可以离线运行。更换电脑时使用完整源码重新安装，不要搬移旧的 `.venv`。

### 使用与退出

- 启动器会打开 [本机页面](http://127.0.0.1:8797/)。重复启动会检查墨序版本并复用已运行的服务。若浏览器没有自动打开，请手动打开本机页面。
- 保持终端开启。工作完成后在终端按 **Ctrl+C** 停止服务，关闭网页不会退出程序。
- 作业和自定义模板保存在用户主目录的 `.moxu`。可在启动前将 `MOXU_DATA` 设置为其他本地目录。端口被占用时可改用环境变量 `MOXU_PORT`。
- ZIP 和 PNG/JPG 可直接导入。RAR 需要系统的 libarchive 支持该压缩格式，无法读取时可先在本机解压，再导入图片。
- 启动命令可加 `--offline` 禁止自动安装、`--no-open` 不自动打开浏览器、`--check` 仅验证依赖。例子为 `./启动墨序.command --offline --check`。

## English

**Windows portable build.** On Windows 10/11 x64, extract the entire Windows ZIP and double-click `MoXu.exe`. Keep the `_internal` directory alongside it. No Python installation or internet connection is required. This build is unsigned. Verify the SHA-256 checksum from the release page.

**Offline Mac build.** Requires Apple Silicon and macOS 15 or later. Extract the entire ZIP with Archive Utility. Double-click `启动墨序.command` next to the `bin` folder. No Python installation or internet connection is required. This local build is not notarized. Verify its origin before use and keep system protections enabled.

The public offline build supports the demo and custom layouts. It omits OpenCV. To access legacy eight-page templates and their jobs, use the source distribution with your own private assets.

**Source package.** Install 64-bit Python 3.12 with venv. On Windows enable the Python launcher or add Python to PATH. Extract to a writable folder and use the launcher in the table above. First setup and dependency updates require internet access. The installer uses only the project's `.venv`. Once setup is complete the app works offline.

**Operation.** Keep the terminal open and visit [the local app](http://127.0.0.1:8797/). Starting again reuses a matching server. Press **Ctrl+C** in the terminal to stop. Jobs and custom templates are stored in `~/.moxu`. Set `MOXU_DATA` or `MOXU_PORT` before starting to change the directory or port. RAR support depends on system libarchive. ZIP and individual PNG/JPG files work without it.

**Options.** Use `--offline` to disallow installation, `--no-open` to skip the browser or `--check` to verify dependencies without launching the server.

### Building the Windows ZIP

On x64 Windows with Python 3.12, start with a clean working copy. Run these commands in PowerShell at the repository root.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes --only-binary=:all: -r tools/windows/requirements.txt
.\.venv\Scripts\python.exe -B tools/build_windows.py
```

The builder places the ZIP and checksum in `dist` after running the extracted executable in a temporary directory. It checks both demo and custom-template exports. The Windows workflow also builds on demand. Publishing requires an explicit request on the main branch and cannot replace existing release files.

### Local Mac release build for maintainers

From the source root on an Apple Silicon Mac, use an independent CPython 3.12 and a disposable directory outside the project. These commands create a local ZIP only.

```sh
work=$(mktemp -d)
python3.12 -m venv "$work/venv"
"$work/venv/bin/python" -m pip install --only-binary=:all: -r requirements.txt PyInstaller==6.22.3
"$work/venv/bin/python" -I -B tools/build_macos.py --work-dir "$work"
```

The builder uses an explicit file list and includes dependency licenses. The ZIP contains synthetic demo inputs. Keep local job data, private templates and the build environment out of source releases.
