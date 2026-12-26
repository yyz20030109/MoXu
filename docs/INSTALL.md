# 墨序 MoXu 0.2.0

## 中文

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

**Offline Mac build.** Requires Apple Silicon and macOS 15 or later. Extract the entire ZIP with Archive Utility. Double-click `启动墨序.command` next to the `bin` folder. No Python installation or internet connection is required. This local build is not notarized. Verify its origin before use and keep system protections enabled.

The public offline build supports the demo and custom layouts. It omits OpenCV. To access legacy eight-page templates and their jobs, use the source distribution with your own private assets.

**Source package.** Install 64-bit Python 3.12 with venv. On Windows enable the Python launcher or add Python to PATH. Extract to a writable folder and use the launcher in the table above. First setup and dependency updates require internet access. The installer uses only the project's `.venv`. Once setup is complete the app works offline.

**Operation.** Keep the terminal open and visit [the local app](http://127.0.0.1:8797/). Starting again reuses a matching server. Press **Ctrl+C** in the terminal to stop. Jobs and custom templates are stored in `~/.moxu`. Set `MOXU_DATA` or `MOXU_PORT` before starting to change the directory or port. RAR support depends on system libarchive. ZIP and individual PNG/JPG files work without it.

**Options.** Use `--offline` to disallow installation, `--no-open` to skip the browser or `--check` to verify dependencies without launching the server.

### Local release build for maintainers

From the source root on an Apple Silicon Mac, use an independent CPython 3.12 and a disposable directory outside the project. These commands create a local ZIP only.

```sh
work=$(mktemp -d)
python3.12 -m venv "$work/venv"
"$work/venv/bin/python" -m pip install --only-binary=:all: -r requirements.txt PyInstaller==6.22.3
"$work/venv/bin/python" -I -B tools/build_macos.py --work-dir "$work"
```

The builder uses an explicit file list and includes dependency licenses. The ZIP contains synthetic demo inputs. Keep local job data, private templates and the build environment out of source releases.
