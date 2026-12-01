# 工程结构与文件职责

`main.py` 连接 Tk 界面与后台服务。翻译客户端、配置与历史管理、更新程序都可独立于 Tk 使用，下表按职责列出入口。

## 应用源码

一次翻译从 `TranslatorApp._do_translate()` 开始。主窗口保存本次请求的原文和引擎设置，`WindowTasks` 在后台执行 `TranslationRequest.translate()`。结果回到 Tk 主线程后，主窗口核对请求和当前原文，再显示译文、按设置复制和记录历史。翻译期间只保留最新的待译原文，关闭自动翻译会取消排队的自动请求，手动提交和复制即译可继续执行。

| 文件 | 职责 |
| --- | --- |
| [src/main.py](../src/main.py) | 应用入口和主窗口。连接手动翻译、自动翻译和复制即译，管理当前请求、待译原文和译文，响应交换、终止、复制与历史回填。维护软件名称、版本、作者和发布日期，供帮助页展示。更新检查共用该版本号。 |
| [src/translator.py](../src/translator.py) | 解析“自动中英”目标，将语言编号转换为各服务所需的参数，发送请求并解析响应。谷歌、百度、DeepL 各有客户端，两个 AI 槽位共用 OpenAI 兼容客户端。 |
| [src/config.py](../src/config.py) | 定义数据路径、语言和配置字段。文件与设置表单共用文本和数值规则，以及多接口引擎的选项。`ConfigManager` 合并不同窗口修改的字段，`HistoryManager` 管理去重、条数限制和删除。配置和历史分别加锁并原子写入。 |
| [src/tasks.py](../src/tasks.py) | 将后台操作和 Tk 回调连接起来。不同网络请求可独立完成，配置和历史各自按提交顺序读写。窗口关闭时移除界面回调，文件队列继续处理已接收的操作。 |
| [src/widgets.py](../src/widgets.py) | 管理控件样式、图标和对话框布局。普通控件比系统界面字号大 1 磅，正文和标题再大 1 磅。工具按钮和设置页签共用状态配色，原文、译文、帮助正文和历史表格共用带滚动条的细边框。子窗口沿用主窗口的默认宽度和最小宽度，底栏共用单行提示和等宽按钮。`ChoiceBox` 在原生下拉框上将引擎和语言名称映射到稳定编号。`TextPanes` 管理分隔条、等量伸缩和两行最小高度。 |
| [src/settings.py](../src/settings.py) | 管理页签表单和未保存提示，按所有表单所需的最大宽高预留空间。连接测试使用当前页的参数和请求超时。保存时校验全部页签，写盘成功后将提交的快照交给主窗口，保留期间的新输入。 |
| [src/views.py](../src/views.py) | 历史窗口支持预览、回填、单条删除和清空。拖动表头分隔线可调整时间列宽度。窗口缩窄到原文列的最小宽度后，时间列也会收窄，拉宽窗口即可恢复。帮助窗口显示使用指南，底栏提供项目主页、更新检查、下载进度和取消操作。 |
| [src/desktop.py](../src/desktop.py) | 配置 Windows DPI 感知和任务栏标识，调用系统文件管理器打开目录。剪贴板监听器按序号识别新的复制操作，主窗口在写入译文前也用它检查是否有新原文待处理。 |
| [src/updates.py](../src/updates.py) | 查询 GitHub 正式版并比较版本。为 Windows x64 目录版选择可验证的附件，校验下载大小、SHA-256 和包内布局，将安装交给更新助手，并在新版启动后写入确认。 |
| [src/__init__.py](../src/__init__.py) | 将 `src` 标记为 Python 包，供应用模块统一通过 `src.*` 导入。 |

## 启动、构建与更新脚本

| 文件 | 职责 |
| --- | --- |
| [run.bat](../run.bat) | 从 Windows 双击运行源码。以仓库为工作目录，通过 `pythonw -m src.main` 打开主窗口。 |
| [build.bat](../build.bat) | 准备项目虚拟环境和 PyInstaller，在 `build/` 暂存目录版或单文件版，成功后将产物放入 `dist/River Translate/`。重新打包时保留已有的 `user_data/`。 |
| [assets/apply-update.ps1](../assets/apply-update.ps1) | 随 Windows 目录版分发。收到安装许可并等到旧进程退出后，替换 EXE 和 `_internal/`，再启动新版。启动确认后清理备份，新版提前退出时尝试恢复旧文件。 |

## 文档、资源与仓库文件

| 文件 | 用途 |
| --- | --- |
| [README.md](../README.md) | 用户指南，说明下载、日常操作、引擎设置、备份和升级。 |
| [AGENTS.md](../AGENTS.md) | 维护指南，包含源码启动和打包命令，以及修改代码和制作发行包时的兼容约定。 |
| [docs/architecture.md](architecture.md) | 本文，按文件定位实现、脚本和资源，并说明一次翻译怎样经过相关模块。 |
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
