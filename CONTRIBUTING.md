# 参与贡献 · Contributing

建议先阅读 [使用教程](docs/GUIDE.md)，运行模拟卷。请只用虚构数据复现问题。不要在日志、文件名、图片、配置名或测试中带入学生信息、学校内部标识或无权分发的模板。

**报告问题**时请说明系统、Python 版本、启动方式、最小复现步骤、期望及实际结果。定位裁剪问题时，可提供使用合成样例导出的配置和题号。请勿公开安全问题的可利用细节，参阅 [SECURITY.md](SECURITY.md)。

**修改代码**时请把一次改动集中在一个问题，补充可重复的测试，涉及页面布局时检查电脑与窄屏。依赖有变更时同步更新安装文档及打包脚本，新增素材时注明来源和许可。

## Local checks

Use Python 3.12 with the pinned packages from [requirements.txt](requirements.txt). Run from the project root.

```sh
python -m unittest discover -s tests -v
node --check web/app.js
node --check web/editor.js
```

The tests run on synthetic inputs. Node is optional and used only for JavaScript syntax checks. To regenerate the fictional materials, run the following in a clean working copy. These commands replace the corresponding demo files.

```sh
python tools/generate_demo.py
python tools/generate_workflow.py
```

For changes to coordinate calculations, cover non-square, cropped or mixed-size pages and both source sides. Test blank responses, boundary contact and leading zeros. Keep stored mappings independent of the absolute path to the original files. Source rectangles use side 0 or 1. PDF rectangles are indexed from page 1. Each rectangle records left, top, right and bottom as fractions of the visible page.

## Release checklist

1. Run the tests and inspect the demo from a new local data folder. Confirm the ZIP contains one PDF per valid ID.
2. Inspect sample images, output metadata, docs and the source manifest. Never package a complete working directory containing student data.
3. Build the source archive with `python tools/package_source.py`. Test the extracted archive. See [INSTALL.md](docs/INSTALL.md) for the separate macOS build.
4. Review changes to licenses, the change log and both READMEs. Only share artifacts for which distribution is authorized. The local packaging tools have no publishing step.
