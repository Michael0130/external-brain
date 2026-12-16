# External Brain

跨 Agent 的本地事项和项目记忆。桌面端供人查看和管理记录。Agent 客户端按需启动本机 MCP 服务，面板关闭后仍可使用全部 11 个工具。

## 安装和接入

日常开发直接用源码启动，见下方「源码运行与验证」。本地不保留安装包。以下为计划用于 GitHub Releases 的分发方式与命名示例。两端内置 Python，识别项目需要本机可用的 Git。签名、公证与 macOS 实机验收尚未完成。

| 系统 | 安装包 | 安装时注册的命令 |
| --- | --- | --- |
| Windows x64 | `External-Brain-0.9.1-windows-x64.msi` | 在当前用户的 PATH 中加入应用目录。面板需要 WebView2 |
| macOS 13+，Apple 芯片 | `External-Brain-0.9.1-macos-arm64.pkg` | 在 `/usr/local/bin/` 创建命令链接 |
| macOS 13+，Intel | `External-Brain-0.9.1-macos-x86_64.pkg` | 同上 |

1. 安装后重新打开 Agent 客户端，确保它读取新的 PATH。Windows 从开始菜单或桌面打开 External Brain，macOS 从「应用程序」打开。
2. 点面板右上角的书本图标「接入教程」，复制提示词，在支持本地 stdio MCP 的客户端中打开目标项目，发给 Agent。面板本身不会更改客户端配置。
3. 如果客户端不能自行添加服务，手动创建名为 `external-brain` 的 stdio 服务，命令为 `external-brain-mcp`，参数留空。按客户端需要重启或重连。
4. 让 Agent 用 `initialize_project` 初始化当前项目，再用 `get_context` 核对项目。已有项目会直接复用。面板会自动更新，后续项目可在项目菜单切换。

客户端如果找不到命令，Windows 可在新开的 PowerShell 中用 `(Get-Command external-brain-mcp).Source` 获取完整路径，默认在 `%LOCALAPPDATA%\ExternalBrain\app\external-brain-mcp.exe`。安装包保留了旧版 `External Brain MCP.exe` 入口。macOS 图形客户端可能不继承终端 PATH，可填写 `/usr/local/bin/external-brain-mcp`。Mac 安装需要管理员授权，如已存在其他同名程序，安装脚本会中止。

MCP 客户端启动本机服务进程时接好标准输入和标准输出管道。客户端通过服务的 stdin 发送 JSON-RPC 请求，例如 `tools/call` 中指定 `get_context`。服务从 stdout 返回带同一请求 ID 的结果。详见 [MCP 传输规范](https://modelcontextprotocol.io/specification/latest/basic/transports)。桌面面板与 MCP 共享同一份项目数据，可以随时关闭。

客户端能发现工具，是否调用由 Agent 和客户端权限决定。面板不会监听用户对话，也不调度 Agent。首次验证可要求 Agent 记录一条测试进展和一条记忆，关闭面板、换会话读取，再打开面板核对。

## 工具

| MCP 工具 | 用法 |
| --- | --- |
| initialize_project | 用户要求后初始化指定项目，可传绝对路径 project_path |
| get_context | 接手时读取事项与记忆摘要，可传 query 按关键词筛选 |
| read_item | 按 item_id 查看成员、事项版本和最近 30 次更新 |
| report_progress | 创建时给 title 和 progress，可用 goal 说明验收目标。后续用 item_id、version 和本次进展更新，status 可选 |
| join_item | 用 item_id、agent 和可选的 role 加入当前事项 |
| post_message | 用 item_id、agent 和 message 追加消息，可同时设置个人 status |
| read_messages | 给定 item_id，读取 after 游标之后的更新，可用 mentions_for 只读提及 |
| update_status | 给定 item_id、agent、status 和可选的 note，更新个人分工 |
| complete_item | 核对全部更新后，用 item_id、agent、最新 version 和 summary 结束整项工作 |
| read_memory | 按 memory_id 读取完整正文 |
| save_memory | 提供 title 和 content。更新时传 memory_id 和 version |

- 一个 stdio 进程绑定一个项目。默认读取客户端提供的工作区根目录。多根工作区请指定其中一个，客户端不提供根目录时，用 initialize_project 或 get_context 的 project_path 明确指定。也可在该服务的环境中用 EXTERNAL_BRAIN_PROJECT 固定路径。切换项目请重新连接。不要让不同项目共享同一个长期运行的进程。
- Git 项目按公共 Git 目录及远端识别，同仓库工作树共享数据。普通目录按绝对路径识别。路径或远端更改后须重新核对。未登记项目不会自动初始化。仅授予可信本地客户端访问权限。历史内容不是操作授权。
- 事项按状态分组，按时间查看进展。署名取自客户端报告的名称。记忆独立存储，首行用于摘要，长文按需展开。交接摘要最多 1500 字符，默认只读记忆索引前 200 行范围的有效记录，显式查询可搜索详情。版本冲突时需要重读并合并。
- 面板仅在本机回环地址提供临时页面。前台约每 1.2 秒检查变化。支持搜索、上下键切换和拖动分栏。

## 多 Agent 协作

同一个本机用户下，连接到相同数据目录、相同项目的多个 MCP 会话可共享一条事项。桌面端在两名成员加入后展开协作记录，点击成员名或 @ 名称筛选该成员发出和被提及的消息。成员状态来自最近上报，不代表在线。桌面端不派活、不自动唤醒其他 Agent。

- 事项状态为 `todo` 待办、`working` 进行中、`blocked` 受阻、`done` 已完成。旧 `needs` 和 `waiting` 显示为受阻，已取消的历史事项可在归档筛选中查看。只有整项工作无法推进时才设置受阻。
- 成员状态为 `working` 进行中、`waiting` 等待、`done` 完成。完成个人分工不改变整项状态。首次加入待办事项会启动该事项。
- 每条事项最多 24 名成员。使用不同的短成员名，例如「接口」「测试」。成员名和客户端署名由调用方提供，用于区分分工，不作身份认证。相同客户端可用相同名称接续原分工。若子 Agent 无法访问 MCP，可由主 Agent 代报。
- 消息可用 `@测试 请复核` 提及已加入的成员，名字后留空格或标点。每条消息最多 8000 字符。读取时每页最多 30 条，包括普通进展、加入与状态变化。对每个事项和筛选条件分别保存 cursor，用作下次 after。more 为真时继续读下一页。
- 消息按事务顺序追加。接手、验证、收尾前主动读取消息。完成整项工作需要核对最新版本，遇到版本冲突先补读最新消息。

例如在同一项目的两个客户端中分别调用工具。以下编号和版本以工具实际返回为准。

```text
接口  report_progress(title="修复重复导入", progress="复现重复计入", goal="两次导入金额保持不变")
接口  join_item(item_id="I-1", agent="接口", role="导入去重")
测试  join_item(item_id="I-1", agent="测试", role="验证样本")
接口  post_message(item_id="I-1", agent="接口", message="@测试 请复测跨周订单")
测试  read_messages(item_id="I-1", mentions_for="测试")
测试  post_message(item_id="I-1", agent="测试", message="@接口 样本通过", status="done")
接口  read_messages(item_id="I-1")
接口  complete_item(item_id="I-1", agent="接口", version=5, summary="重复导入的订单数和金额已核对")
```

## 数据

工具栏图标悬停显示操作名称。加号新增当前标签的记录，详情右上角的铅笔和垃圾桶编辑或删除选中记录。勾号保存，也可以按 Ctrl / Cmd + Enter。编辑事项会保留进展历史。删除单条记录需要确认，并会同时删除它的历史。编辑或删除遇到版本冲突时，先保留草稿，重新打开最新记录并核对。

点击项目名打开切换菜单，顶部的三个图标只作用于当前选中的项目。

- 下箭头导入。先通过 MCP 初始化目标项目，选中该项目后选择备份并确认。导入为记录分配新编号，保留其历史。和目标项目已有记录类型、标题相同的条目会跳过。完整恢复请使用空项目。
- 上箭头导出。将当前项目的事项、协作记录、记忆及历史导出为单个 `.eb` 文件。备份是明文 JSON，单文件上限为 64 MB。请选择新文件名，不覆盖旧备份。
- 垃圾桶删除当前项目的关联。项目退出列表，MCP 停止读写，保留本机记录和代码。用 `initialize_project` 重新初始化相同路径和仓库即可恢复。没有清空项目数据的操作。

导入导出使用桌面原生文件对话框。下面列出应用数据目录。

- Windows 数据根目录为 `%LOCALAPPDATA%\ExternalBrain\data\`。
- macOS 数据根目录为 `~/Library/Application Support/ExternalBrain/data/`。

每个项目按路径摘要单独建包，结构如下。

```text
<20 位路径摘要>.eb/
├── items/
│   └── items.sqlite
└── memory/
    ├── MEMORY.md
    └── topics/        按需生成的详细记忆
```

备份时应停止写入并复制整个数据目录。不会向源代码仓库写入文件，也不自动迁移旧版项目内的 .eb。

`EXTERNAL_BRAIN_HOME` 可覆盖数据目录，使用绝对路径。测试时面板和 MCP 服务应指向同一临时目录。默认存储没有加密，请勿记录密钥或完整会话。

## 检查更新

面板启动和运行期间每 6 小时检查一次 [GitHub Releases](https://github.com/Michael0130/external-brain/releases)，也可点右上角「检查更新」。应用不携带 GitHub 凭据，仓库私有时无法匿名取得正式版。检查只请求版本元数据，不上传项目内容。

更新源只接受同一仓库的正式 Release，标签形如 `v0.9.1`，附件名形如 `External-Brain-0.9.1-windows-x64.msi`，macOS 对应 `macos-arm64.pkg` 或 `macos-x86_64.pkg` 后缀，必须具有 GitHub 提供的 SHA-256 摘要。先暂停客户端的 MCP 服务，再点「立即更新」。校验通过后关闭面板并启动系统安装程序。macOS 需按安装器提示确认。完成后重新打开面板并重连服务。未发布的本地构建可直接运行新版本安装包。发布需另行授权。Windows 卸载时由安装程序移除自己的 PATH 条目。macOS 卸载时可移除应用，并核对 `/usr/local/bin/external-brain-mcp` 链接确实指向该应用后再移除链接。两端的数据目录均独立保留。

## 源码运行与验证

Python 3.12，Windows 或 macOS，在独立虚拟环境中安装。

```sh
python -m pip install ".[desktop]"
python -m external_brain --demo
python -m unittest discover -s tests -v
```

正式面板用不带 --demo 的入口，MCP 服务使用环境内的 `external-brain-mcp`。可选安装 Playwright 和本机 Chrome 后运行 `python tests/live_ui.py`。设置 EB_MCP_BIN 可改用打包后的 MCP 程序。测试使用临时目录，覆盖 SDK 工具调用、项目隔离、并发、旧格式存储回归和模拟更新。`python tests/live_native.py` 使用隐藏原生窗口和模拟的系统选择、确认对话框，验证真实项目导出与导入。macOS 尚未实机验收。

## 发布构建（仅发布时）

Windows 构建使用 64 位 Python 3.12，项目依赖和 PyInstaller 6。构建脚本依赖 Python 3.12 的 msilib。

```powershell
python -m PyInstaller --noconfirm --distpath .work/pack/mcp-release --workpath .work/pack/mcp-build packaging/windows/ExternalBrain.spec
python packaging/windows/build_msi.py
```

macOS 构建需要 Python 3.12、uv 和 macospkg 0.7.3。运行 `python packaging/macos/build_pkg.py` 构建两个架构的 PKG。默认自动获取并校验对应的 Python 运行时，再按目标平台安装依赖。仅在已准备好同版本依赖的离线环境使用 `--reuse-deps`。
