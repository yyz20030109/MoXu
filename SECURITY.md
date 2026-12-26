# 本机数据与安全 · Local data and security

墨序为单用户电脑设计。默认仅监听 `127.0.0.1:8797`，无账号认证或多用户隔离。同一电脑的其他进程可能访问该端口。请使用受信任的设备与来源明确的文件，避免端口转发、公网代理和共享账号。

- 任务输入副本、裁片和成品默认存入 `~/.moxu/jobs/`，自定义模板和未完成的 PDF 草稿在 `~/.moxu/templates/`。可用 `MOXU_DATA` 指定其他本地目录。数据以普通文件保存，应用不额外加密。
- 模板编辑时选用的参考扫描件仅由浏览器用于定位。点击导入时，批量扫描件会传到本机服务。自定义 PDF 选择后即在本机缓存。退出编辑器时会尝试清理未保存草稿，启动时会清理超过一天的草稿。
- 删除任务会清除工作台管理的该任务副本。下载目录、原始文件、已导出的配置、系统备份及同步副本需另行管理。请先确认所需文件已另存。
- 软件运行不依赖外部服务。源码首次安装需要获取 Python 依赖。应用自身不收集使用遥测。
- 涉及安全或隐私的反馈，请通过维护者提供的私密联系渠道提交最小化说明。未配置私密渠道时，请先请求建立渠道。请勿在公开讨论中附上真实学生信息、敏感日志或可直接利用的细节。

## English

Run this single-user tool on a trusted computer. It binds to loopback and provides no user authentication. Other local processes may be able to reach it. Keep the service off public networks. Only open trusted documents and archives.

`MOXU_DATA` defaults to `~/.moxu`. Job copies and results live under `jobs/`. Template PDFs, drafts and mappings live under `templates/`. Data is stored as ordinary files without separate application encryption. Reference images used only for drawing rectangles stay in the browser. Batch inputs and template PDFs are sent to the local process. Deleting a job leaves original files, downloads, backups and synchronized copies intact.

The source installer fetches dependencies when necessary. The running workspace needs no cloud service. Report suspected security or privacy issues privately to the maintainer. If no private channel has been established, request one without posting sensitive details. Use synthetic reproductions only.
