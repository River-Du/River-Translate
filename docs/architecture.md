# 工程结构与文件职责

`main.py` 连接 Tk 界面与后台服务。翻译客户端、配置与历史管理、更新程序都可独立于 Tk 使用，下表按职责列出入口。

## 应用源码

一次翻译从 `TranslatorApp._do_translate()` 开始。主窗口保存本次请求的原文和引擎设置，`WindowTasks` 在后台执行 `TranslationRequest.translate()`。结果回到 Tk 主线程后，主窗口核对请求和当前原文，再显示译文、按设置复制和记录历史。翻译期间只保留最新的待译原文，关闭自动翻译会取消排队的自动请求，手动提交和复制即译可继续执行。

| 文件 | 职责 |
| --- | --- |
| [src/main.py](../src/main.py) | 应用入口和主窗口。连接手动翻译、自动翻译和复制即译，管理当前请求、待译原文和译文，响应交换、终止、复制与历史回填。维护软件名称、版本、作者和发布日期，供帮助页展示。更新检查共用该版本号。 |
| [src/translator.py](../src/translator.py) | 解析“自动中英”目标，将语言编号转换为各服务所需的参数，发送请求并解析响应。谷歌、百度、DeepL 各有客户端，两个 AI 槽位共用 OpenAI 兼容客户端。 |
| [src/config.py](../src/config.py) | 定义数据路径、配置默认值和语言。多接口引擎的编号、名称和密钥字段由设置页与校验逻辑共用。`ConfigManager` 按字段合并保存，`HistoryManager` 负责历史去重、条数限制和删除。两个 JSON 文件分别加锁并原子写入。 |
| [src/tasks.py](../src/tasks.py) | 将后台操作和 Tk 回调连接起来。不同网络请求可独立完成，配置和历史各自按提交顺序读写。窗口关闭时移除界面回调，文件队列继续处理已接收的操作。 |
| [src/widgets.py](../src/widgets.py) | 管理控件样式、图标和对话框布局。普通控件比系统界面字号大 1 磅，正文和标题再大 1 磅。工具按钮和设置页签共用状态配色，原文、译文、帮助正文和历史表格共用带滚动条的细边框。子窗口沿用主窗口的默认宽度和最小宽度，底栏共用单行提示和等宽按钮。`ChoiceBox` 在原生下拉框上将引擎和语言名称映射到稳定编号。`TextPanes` 管理分隔条、等量伸缩和两行最小高度。 |
| [src/settings.py](../src/settings.py) | 管理页签表单和未保存提示，按所有表单所需的最大宽高预留空间。连接测试使用当前页的参数和请求超时。保存时校验全部页签，写盘成功后将提交的快照交给主窗口，保留期间的新输入。 |
| [src/views.py](../src/views.py) | 历史窗口支持预览、回填、单条删除和清空。拖动表头分隔线可调整时间列宽度。窗口缩窄到原文列的最小宽度后，时间列也会收窄，拉宽窗口即可恢复。帮助窗口显示使用指南，底栏提供项目主页、更新检查、下载进度和取消操作。 |
| [src/desktop.py](../src/desktop.py) | 配置 Windows DPI 感知和任务栏标识，调用系统文件管理器打开目录。剪贴板监听器按序号识别新的复制操作，主窗口在写入译文前也用它检查是否有新原文待处理。 |
| [src/updates.py](../src/updates.py) | 查询 GitHub 正式版并比较版本。为 Windows x64 目录版选择可验证的附件，校验下载大小、SHA-256 和包内布局，将安装交给更新助手，并在新版启动后写入确认。 |
| [src/__init__.py](../src/__init__.py) | 标记应用包，使启动脚本、应用模块和测试能统一通过 `src.*` 导入。窗口的启动入口在 `main.py`。 |

## 启动、构建与更新脚本

| 文件 | 职责 |
| --- | --- |
| [run.bat](../run.bat) | 从 Windows 双击运行源码。以仓库为工作目录，通过 `pythonw -m src.main` 打开主窗口。 |
| [build.bat](../build.bat) | 准备项目虚拟环境和 PyInstaller，在 `build/` 暂存目录版或单文件版，成功后将产物放入 `dist/River Translate/`。重新打包时保留已有的 `user_data/`。 |
| [assets/apply-update.ps1](../assets/apply-update.ps1) | 随 Windows 目录版分发。收到安装许可并等到旧进程退出后，替换 EXE 和 `_internal/`，再启动新版。启动确认后清理备份，新版提前退出时尝试恢复旧文件。 |

## 回归测试

在仓库根目录执行 `python -m unittest discover`。文件按要验证的行为组织。同一个功能的磁盘规则和窗口交互可以分别测试，例如历史记录的去重与历史表格的列宽。

| 文件 | 验证范围或用途 |
| --- | --- |
| [tests/__init__.py](../tests/__init__.py) | 将用例组织为 `tests` 包，支持从仓库根目录发现测试和导入共享测试工具。 |
| [tests/app_case.py](../tests/app_case.py) | 创建使用临时配置和历史的 Tk 主窗口。用例可控制网络任务的完成顺序、推进 Tk 事件，并在结束时等待已提交的文件操作。 |
| [tests/test_config.py](../tests/test_config.py) | 旧配置补齐、非法值和 Provider 名称修正，多个窗口或进程修改不同字段时的合并，以及写入失败后保留原文件。 |
| [tests/test_desktop.py](../tests/test_desktop.py) | 模拟剪贴板内容和序号变化，检查暂时占用后的重试、跳过非文本内容及识别程序自己的复制。 |
| [tests/test_engines.py](../tests/test_engines.py) | 自动中英的加权边界、引擎配置与工厂及设置页的一致性，以及重命名、回填历史和重复选择对当前选项与翻译请求的影响。 |
| [tests/test_translator_responses.py](../tests/test_translator_responses.py) | 用模拟响应检查引擎请求的地址、参数和密钥头，验证分段译文、空结果、响应格式错误及网络超时的处理。 |
| [tests/test_translation_flow.py](../tests/test_translation_flow.py) | 验证字数上限、原文格式、自动翻译排队与过期结果丢弃，也检查请求是否沿用提交时的设置、结果是否交回 Tk 主线程，以及历史是否保留原选语言。 |
| [tests/test_output_actions.py](../tests/test_output_actions.py) | 检查交换、回填、复制和清空，覆盖译后复制遇到新原文、译文与状态文案相同、历史写入失败时的行为。 |
| [tests/test_settings_persistence.py](../tests/test_settings_persistence.py) | 对照表单、主窗口和磁盘配置，检查保存期间的新编辑、失败重试及过期连接测试的反馈，同时验证设置打开时的自动翻译和剪贴板行为。 |
| [tests/test_history.py](../tests/test_history.py) | 验证历史文件的并发读写、去重、上限、暂停记录、单条删除与清空，覆盖旧记录、只读目录和损坏文件。 |
| [tests/test_history_ui.py](../tests/test_history_ui.py) | 验证删除选中记录、拖动表头和缩放窗口。检查文件被锁定时窗口仍能响应、写入失败提示属于对应译文，以及关闭窗口后的写入。 |
| [tests/test_window_layout.py](../tests/test_window_layout.py) | 在 Tk 窗口中实际调整尺寸，检查原生下拉框、字数提示、单行底栏、分隔条两端的等量伸缩、两行最小高度及高显示缩放下的布局。 |
| [tests/test_updates.py](../tests/test_updates.py) | 核对帮助页的软件信息，验证正式版标签比较、手动下载入口、重试、取消和安装交接。 |
| [tests/test_windows_update.py](../tests/test_windows_update.py) | 在临时目录检验目录版识别、附件选择、校验与解压、取消后的清理及启动确认。Windows 专用用例还验证与 PowerShell 助手的交接。 |
| [tests/test_imports.py](../tests/test_imports.py) | 在新解释器中先导入配置和翻译模块，再导入主窗口，核对导入的类对象和 Python 模块搜索路径。 |

## 文档、资源与仓库文件

| 文件 | 用途 |
| --- | --- |
| [README.md](../README.md) | 用户指南，说明下载、日常操作、引擎设置、备份和升级。 |
| [AGENTS.md](../AGENTS.md) | 维护指南，包含运行、测试、打包命令，以及修改代码和制作发行包时的兼容约定。 |
| [docs/architecture.md](architecture.md) | 本文，按文件定位实现、脚本、测试和资源，并说明一次翻译怎样经过相关模块。 |
| [LICENSE](../LICENSE) | MIT 许可正文，规定使用、修改和分发本项目时的授权与版权声明要求。 |
| [.gitignore](../.gitignore) | 让 Git 忽略用户配置与翻译历史、虚拟环境、缓存、编辑器文件和本地构建产物。 |
| [assets/app.svg](../assets/app.svg) | 可编辑的矢量标志，也是 README 首页展示的图标。 |
| [assets/app.ico](../assets/app.ico) | 包含多个像素尺寸的 Windows 图标。Tk 窗口加载此文件，PyInstaller 也将其用作 EXE 图标并打入资源目录。 |
| [docs/images/app.png](images/app.png) | 原始图标的位图参考，可用来与重绘的矢量标志比对。 |
| [docs/images/homepage.png](images/homepage.png) | README 中的主窗口截图，展示原文、译文和翻译控件的布局。 |
| [docs/images/setting.png](images/setting.png) | README 中的设置窗口截图，供使用者辨认配置界面。 |
| [docs/images/history.png](images/history.png) | README 中的翻译历史截图，展示记录列表的外观。 |

## 本地生成的文件

配置和翻译历史分别保存在 `user_data/config.json` 和 `user_data/history.json`。源码运行时以仓库根目录为基准，打包版以 EXE 所在目录为基准。两个管理类使用各自的 `.lock` 文件协调多个窗口。打包产生的 `.venv/`、`build/` 和 `dist/` 分别存放构建环境、中间文件和可运行程序。
