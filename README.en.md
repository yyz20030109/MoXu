<p align="center"><img src="web/logo.svg" width="60" alt=""></p>
<h1 align="center">MoXu · 墨序</h1>
<p align="center">Turn paired exam scans into individual answer-sheet PDFs on your computer.</p>
<p align="center"><a href="README.md">中文</a> · <strong>English</strong> · <a href="docs/INSTALL.md">Install</a> · <a href="LICENSE">MIT</a></p>

![MoXu workspace with a synthetic mathematics sheet](docs/workbench.png)

A teacher may receive two large scans per student and need a separate, multi-page answer sheet for marking. Map each answer once, preview the first student, then reuse the layout for the rest. MoXu places the actual black pixels inside the chosen rectangles into a PDF. No handwriting transcription or external AI service is required.

## Try it

Choose a download on the [v0.2.0 Beta release page](https://github.com/yyz20030109/MoXu/releases/tag/v0.2.0).

- **Windows 10/11 x64** — [Download the portable ZIP](https://github.com/yyz20030109/MoXu/releases/download/v0.2.0/MoXu-0.2.0-Windows-x64.zip) and use **Extract All**. Double-click `MoXu.exe` and keep `_internal` beside it. No separate Python installation is needed. The program is unsigned.
- **Apple Silicon, macOS 15 or later** — Extract `MoXu-0.2.0-macOS-arm64.zip` and double-click `启动墨序.command`. This offline build is not notarized. See the [installation guide](docs/INSTALL.md).
- **Source** — Extract `MoXu-0.2.0-source.zip`, install **64-bit Python 3.12** and launch `启动墨序.command` on macOS, `启动墨序.bat` on Windows, or `sh ./启动墨序.sh` on Linux. The first source launch installs the pinned dependencies into a project-local virtual environment.

Keep the terminal open. The [local workspace](http://127.0.0.1:8797/) currently uses a Chinese interface. Select **用示例试卷体验** to load six synthetic images. Confirm the sample with **确认样卷，生成全部 3 份**. Filter by **优先复核** to find a blank fifth response and an eighth response near a crop boundary. Use **逐题复核** to compare original and output. **打包下载** exports the completed cards as a ZIP. Press Ctrl+C in the terminal to stop the service.

![Workflow animation with synthetic handwriting, review and export](docs/workflow.gif)

## Make a reusable template

Open **模板工坊** (Template Studio) and select **新建模板** (New template). Choose a static, unencrypted PDF of 1–12 pages, then a reference image for each side. Draw a source rectangle and a destination rectangle for each field. Matching numbers connect the two views. Save with **保存并使用**. You may also edit a copy of the built-in demo and export just the mapping as JSON.

![Mapping an original answer to a target page](docs/editor.png)

- Use paired images named `00000001_1.png` and `00000001_2.png`. IDs have 4–16 digits, including leading zeros. Duplicates and missing sides are reported and excluded. Check the file names yourself before importing.
- Select PNG or JPEG images, one ordinary ZIP or one RAR if the local libarchive supports it. Limit each image to 16 MB and the batch to 1,000 images and 500 MB extracted.
- Use flat, consistently aligned scans. Mappings are relative rectangles. Perspective, rotation and drifting layouts need correction before import. Printed lines inside a rectangle will be copied. Color and grayscale scans are converted to black and white. Inspect results before delivery.
- Up to 99 fields and one optional ID box per layout. Pause and resume a batch from **任务记录** (History). The review tool supports reselecting, blanking or restoring one answer at a time.
- Local data lives under `~/.moxu` by default. Do not expose the server to a network or share real submissions. See [data handling](SECURITY.md).

The [scans](assets/demo.zip), [blank PDF](assets/demo.pdf) and [mapping](assets/demo.json) are synthetic and reproducible. The legacy eight-page adapter requires separate private assets.

## Development

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python server.py --open
```

Use `.venv\Scripts\python.exe` on Windows. There is no JavaScript build step. The local HTTP interface, task queue, input checks and generic PDF layout engine are in `server.py`, `jobs.py`, `intake.py` and `layout.py`.

[Contributing](CONTRIBUTING.md) · [Third-party notices](NOTICE.md) · [Changes](CHANGELOG.md) · [MIT license](LICENSE)
