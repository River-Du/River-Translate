# 工程结构与文件职责

`src/` 采用平铺结构。`main.py` 组装主窗口和服务，翻译、配置校验、文件存储和更新模块都可以单独导入。设置窗口有自己的表单和保存过程，放在 `settings.py`。历史和帮助窗口的交互较少，共用 `views.py`，控件的样式和几何计算集中在 `widgets.py`。

## 应用源码

跟踪一次翻译可以从 `TranslatorApp._do_translate()` 开始。主窗口收集原文和选项，`WindowTasks` 在后台执行 `TranslationRequest.translate()`，再将结果交回 Tk。主窗口核对当前请求和原文后显示译文，按用户设置复制译文、提交历史写入。因此，自动中英方向判断看翻译模块，旧请求何时应当丢弃看主窗口。

| 文件 | 职责 |
| --- | --- |
| [src/main.py](../src/main.py) | 应用入口和主窗口。连接手动翻译、自动翻译和复制即译，管理当前请求、待译原文和译文，响应交换、终止、复制与历史回填。程序版本和帮助正文也在此定义。 |
| [src/translator.py](../src/translator.py) | 解析“自动中英”目标，将语言编号转换为各服务所需的参数，发送请求并解析响应。谷歌、百度、DeepL 各有客户端，两个 AI 槽位共用 OpenAI 兼容客户端。 |
| [src/config.py](../src/config.py) | 定义配置字段、默认值、数值范围、语言和引擎选项。读取旧配置和校验表单共用这里的规则。源码与打包运行时的资源、数据目录也在这里确定。 |
| [src/storage.py](../src/storage.py) | 管理两个 JSON 文件。`ConfigManager` 把本窗口修改的字段合并到磁盘配置，`HistoryManager` 处理历史去重、条数限制和删除。每个文件独立加锁，写入时先写临时文件再替换原件。 |
| [src/tasks.py](../src/tasks.py) | 将后台操作和 Tk 回调连接起来。不同网络请求可独立完成，配置和历史各自按提交顺序读写。窗口关闭时移除界面回调，文件队列继续处理已接收的操作。 |
| [src/widgets.py](../src/widgets.py) | 管理字体、主题、图标和对话框定位。`ChoiceBox` 在显示名称与稳定编号间转换，`TextPanes` 负责原文和译文框的滚动条、分隔条、等量伸缩和最小高度。 |
| [src/settings.py](../src/settings.py) | 管理通用及各引擎页签的编辑内容。测试连接时采用当前页参数，保存时校验全部页签，写入成功后将提交时的配置交给主窗口应用。 |
| [src/views.py](../src/views.py) | 历史窗口展示原文预览和时间，提供回填、单条删除与清空操作。帮助窗口底部负责更新提示、下载进度、取消和打开发布页。 |
| [src/desktop.py](../src/desktop.py) | 配置 Windows DPI 感知和任务栏标识，调用系统文件管理器打开目录。剪贴板监听器通过序号识别新复制的文本，并通知主窗口。 |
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
| [tests/test_engines.py](../tests/test_engines.py) | 自动中英的加权边界、引擎配置与工厂及设置页的一致性，以及重命名和历史回填后引擎选择是否正确。 |
| [tests/test_translator_responses.py](../tests/test_translator_responses.py) | 用模拟响应检查引擎请求的地址、参数和密钥头，验证分段译文、空结果、响应格式错误及网络超时的处理。 |
| [tests/test_translation_queue.py](../tests/test_translation_queue.py) | 控制输入、回填和请求完成的顺序，验证自动翻译计时、待译原文替换，以及旧结果能否干扰新请求。 |
| [tests/test_translation_worker.py](../tests/test_translation_worker.py) | 检查请求保留提交时的设置、慢请求与后续任务可独立完成、结果回到 Tk 主线程，以及历史保留用户原选的语言。 |
| [tests/test_output_actions.py](../tests/test_output_actions.py) | 检查交换语言和文本的规则、复制按钮的可用状态，以及译文恰与状态文案相同或历史写入失败时的表现。 |
| [tests/test_settings_persistence.py](../tests/test_settings_persistence.py) | 对照表单、主窗口和磁盘配置，检查保存期间的新编辑、失败重试及过期连接测试的反馈，同时验证设置打开时的自动翻译和剪贴板行为。 |
| [tests/test_history.py](../tests/test_history.py) | 验证历史文件的并发读写、去重、上限、暂停记录、单条删除与清空，覆盖旧记录、只读目录和损坏文件。 |
| [tests/test_history_ui.py](../tests/test_history_ui.py) | 验证删除选中记录、拖动表头和缩放窗口。检查文件被锁定时窗口仍能响应、写入失败提示属于对应译文，以及关闭窗口后的写入。 |
| [tests/test_window_layout.py](../tests/test_window_layout.py) | 在 Tk 窗口中实际调整尺寸，检查控件对齐、字数栏固定宽度、分隔条两端的等量伸缩、两行最小高度及高显示缩放下的布局。 |
| [tests/test_updates.py](../tests/test_updates.py) | 验证正式版标签比较和帮助页按钮的行为，涵盖手动下载入口、重试、取消和就绪后交接安装。 |
| [tests/test_windows_update.py](../tests/test_windows_update.py) | 在临时目录检验目录版识别、附件选择、校验与解压、取消后的清理及启动确认。Windows 专用用例还验证与 PowerShell 助手的交接。 |
| [tests/test_imports.py](../tests/test_imports.py) | 在新解释器中先导入存储和翻译模块，再导入主窗口，核对导入的类对象和 Python 模块搜索路径。 |

## 文档、资源与仓库文件

| 文件 | 用途 |
| --- | --- |
| [README.md](../README.md) | 面向使用者的入口，说明下载、运行、选择引擎、设置、本地数据和升级，也给出源码测试及打包命令。 |
| [AGENTS.md](../AGENTS.md) | 面向维护者的修改约定，记录配置兼容、Tk 线程、历史读写和发布包格式等约束。 |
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

配置和翻译历史分别保存在 `user_data/config.json` 和 `user_data/history.json`。源码运行时以仓库根目录为基准，打包版以 EXE 所在目录为基准。存储模块使用同目录的 `.lock` 文件协调多个窗口。打包产生的 `.venv/`、`build/` 和 `dist/` 分别存放构建环境、中间文件和可运行程序。
