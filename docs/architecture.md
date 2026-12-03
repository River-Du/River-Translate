# 工程结构与文件职责

应用代码在 `src/`。仓库根目录放置启动和构建工具，`assets/` 存放图标及随目录版分发的更新助手。查找某项行为时，可先看下列入口，再按文件表定位实现。

## 应用源码

- **一次翻译。** 主窗口创建 `TranslationRequest`，由 `WindowTasks` 在后台调用客户端。结果回到主线程后，主窗口核对请求和原文，再显示译文、按设置复制和记录历史。排队、语言交换与剪贴板优先级均在主窗口协调。具体跟踪步骤见[开发时从哪里入手](guides.md#开发时从哪里入手)。
- **一次保存。** 设置页提交本次修改的字段，主窗口交给配置队列，`ConfigManager` 在锁内合并并写盘。写入成功后再将提交的值应用到主窗口。历史读写使用独立队列。
- **一次更新。** 帮助页显示操作和进度，`updates.py` 查询发布信息、下载并校验附件。Windows 目录版由当前安装自带的 PowerShell 助手在程序退出后替换文件。

| 文件 | 职责 |
| --- | --- |
| [src/main.py](../src/main.py) | 应用入口和主窗口。连接手动翻译、自动翻译和复制即译，管理当前请求、待译原文和译文，响应交换、终止、复制与历史回填。维护软件名称、版本、作者和发布日期，供帮助页展示。更新检查共用该版本号。 |
| [src/translator.py](../src/translator.py) | 定义请求快照和翻译客户端，解析「自动中英」的目标语言。各客户端转换语言编号、提交请求和提取译文，共用 HTTP 错误处理。 |
| [src/config.py](../src/config.py) | 定义数据路径、语言和配置规则。`ConfigManager` 校验字段并合并不同窗口的修改，合并结果有变化时才写盘。`HistoryManager` 负责去重、条数限制和删除。两个文件分别加锁并原子替换。 |
| [src/tasks.py](../src/tasks.py) | 将后台操作和 Tk 回调连接起来。不同网络请求可独立完成，配置和历史各自按提交顺序读写。窗口关闭时移除界面回调，文件队列继续处理已接收的操作。 |
| [src/widgets.py](../src/widgets.py) | 管理字体、控件样式、滚动条和子窗口布局。`ChoiceBox` 将显示名称映射到稳定编号。`TextPanes` 管理两栏分隔条、等量伸缩和最小高度。两个文本框共用按段落选择换行方式的逻辑。 |
| [src/settings.py](../src/settings.py) | 管理设置页签和表单。测试连接读取当前引擎，保存时校验全部页签。主窗口尺寸可单独提交。写盘成功后通知主窗口，其他未提交的修改留在草稿中。 |
| [src/views.py](../src/views.py) | 历史表格显示原文摘要和时间，按表格行标识找到完整记录，供右键菜单、回填和删除共用。原文列随窗口伸缩，时间列可手动调宽。帮助窗口显示使用指南，底栏提供主页、更新检查、下载进度和取消操作。 |
| [src/desktop.py](../src/desktop.py) | 配置 Windows DPI 感知和任务栏标识，调用系统文件管理器打开目录。`ClipboardMonitor` 负责读写剪贴板，在 Windows 上按序号区分外部复制和程序自己的复制。 |
| [src/updates.py](../src/updates.py) | 查询 GitHub 正式版并比较版本。为 Windows x64 目录版选择可验证的附件，校验下载大小、SHA-256 和包内布局，将安装交给更新助手，并在新版启动后写入确认。 |
| [src/__init__.py](../src/__init__.py) | 将 `src` 标记为 Python 包，供应用模块统一通过 `src.*` 导入。 |

## 启动、构建与更新脚本

| 文件 | 职责 |
| --- | --- |
| [run.bat](../run.bat) | 从 Windows 双击运行源码。优先选择项目虚拟环境里的 `pythonw.exe`，以仓库为工作目录启动 `src.main`。 |
| [build.bat](../build.bat) | 在 `build/` 暂存 PyInstaller 目录版或单文件版，再将产物放入 `dist/River Translate/`，保留 `user_data/`。替换失败时尝试恢复旧运行时。如果构建中途退出，重跑脚本会先处理留下的备份。 |
| [package_release.py](../package_release.py) | 构建机上的发布工具，由同目录的 `build.bat release` 调用。检查目录版的必需文件，将 EXE 和 `_internal/` 封装为 ZIP，输出附件路径和 SHA-256。版本号和附件名规则复用应用代码。 |
| [assets/apply-update.ps1](../assets/apply-update.ps1) | 随 Windows 目录版分发。收到安装许可并等到旧进程退出后，替换 EXE 和 `_internal/`，再启动新版。启动确认后清理备份，新版提前退出时尝试恢复旧文件。 |

## 文档、资源与仓库文件

| 文件 | 用途 |
| --- | --- |
| [README.md](../README.md) | 项目首页，介绍软件、首次翻译与源码启动方式。 |
| [docs/guides.md](guides.md) | 用户操作、参数含义、异常处理，以及常见开发任务的实现入口。 |
| [CONTRIBUTING.md](../CONTRIBUTING.md) | 贡献者的设计取舍、验证方法、Git 提交与发布流程。 |
| [AGENTS.md](../AGENTS.md) | 智能体的修改边界、需保留的行为和交付检查。 |
| [docs/architecture.md](architecture.md) | 本文，按文件定位实现、脚本和资源，并说明一次翻译怎样经过相关模块。 |
| [LICENSE](../LICENSE) | MIT 许可正文，规定使用、修改和分发本项目时的授权与版权声明要求。 |
| [.gitignore](../.gitignore) | 让 Git 忽略用户配置与翻译历史、虚拟环境、缓存、编辑器文件和本地构建产物。 |
| [assets/app.svg](../assets/app.svg) | 可编辑的矢量标志，也是 README 首页展示的图标。 |
| [assets/app.ico](../assets/app.ico) | 包含多个像素尺寸的 Windows 图标。Tk 窗口加载此文件，PyInstaller 也将其用作 EXE 图标并打入资源目录。 |
| [docs/images/app.png](images/app.png) | 原始图标的位图参考，可用来与重绘的矢量标志比对。 |
| [docs/images/homepage.png](images/homepage.png) | README 中的主窗口截图，展示原文、译文和翻译控件的布局。 |
| [docs/images/setting.png](images/setting.png) | 使用指南中的引擎配置示例。 |
| [docs/images/general.png](images/general.png) | 展示通用设置和保存、恢复主窗口大小的入口。 |
| [docs/images/history.png](images/history.png) | 使用指南中的历史列表与操作按钮示例。 |

## 本地生成的文件

配置和翻译历史分别保存在 `user_data/config.json` 和 `user_data/history.json`。源码运行时以仓库根目录为基准，打包版以 EXE 所在目录为基准。两个管理类使用各自的 `.lock` 文件协调多个窗口。打包产生的 `.venv/`、`build/` 和 `dist/` 分别存放构建环境、中间文件和可运行程序。
