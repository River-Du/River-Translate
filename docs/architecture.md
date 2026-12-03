# 工程结构与文件职责

River Translate 的应用代码在 `src/`，启动和构建脚本在仓库根目录，图标与 Windows 更新助手在 `assets/`。界面通过主窗口协调翻译、剪贴板和数据写入。定位问题时，可以从触发操作的窗口沿下列流程查到负责模块。

## 主要流程

| 操作 | 数据怎样流动 |
| --- | --- |
| 翻译一段原文 | `TranslatorApp._do_translate()` 检查原文和字数，`TranslationRequest.from_config()` 固定本次使用的语言、客户端和超时。`WindowTasks` 在后台执行翻译。主线程的 `_on_translated()` 核对当前请求和原文，再显示译文、处理译后复制和写入历史。 |
| 编辑、交换语言或接收剪贴板文字 | 主窗口分别处理原文显示和翻译触发。编辑及交换方向共用自动翻译的延时，外部复制的新原文可立即提交。历史回填直接恢复保存的译文。剪贴板序号由 `ClipboardMonitor` 管理。 |
| 测试和保存设置 | 设置页持有表单草稿。测试连接用当前参数创建客户端。保存时校验所有页签，将快照交给配置队列。写盘成功后主窗口应用该快照，表单保留写盘期间的新输入。历史使用另一条有序队列。 |
| 检查并安装更新 | 帮助页发起查询并显示结果。`updates.py` 比较版本、选择附件并校验下载。Windows x64 目录版由当前安装自带的 PowerShell 助手等待旧进程退出，再替换文件。新版主窗口完成初始化后确认启动，助手随即清理备份。 |

## 应用源码

| 文件 | 负责什么 |
| --- | --- |
| [src/main.py](../src/main.py) | 程序入口和主窗口。协调翻译请求的排队、终止与交付，处理语言交换、剪贴板优先级和历史回填。软件名、版本号、作者和发布日期也在这里定义。 |
| [src/translator.py](../src/translator.py) | 翻译请求、客户端工厂和各引擎协议。解析「自动中英」的实际目标语言，共用请求和错误处理，各客户端负责语言映射、认证参数和译文提取。 |
| [src/config.py](../src/config.py) | 数据路径、稳定编号和配置字段规则。`ConfigManager` 合并修改、校验并写入配置，`HistoryManager` 管理历史去重、条数限制和删除。两个文件分别加锁并原子替换。 |
| [src/tasks.py](../src/tasks.py) | 在后台执行任务，通过 Tk 主线程交付结果。网络请求可以独立完成，文件队列按提交顺序处理。窗口关闭后，已接收的文件写入继续完成。 |
| [src/desktop.py](../src/desktop.py) | 与操作系统交互，包括 Windows DPI 感知、任务栏标识、打开数据目录和剪贴板。Windows 上用剪贴板序号识别外部复制。 |
| [src/widgets.py](../src/widgets.py) | 共用的字体、控件样式、子窗口布局和正文编辑操作。`ChoiceBox` 对应显示名与稳定编号，`TextPanes` 负责分隔条、等量伸缩和两行最小高度。显示折行在这里按段落处理。 |
| [src/settings.py](../src/settings.py) | 设置窗口、各页签草稿、校验与保存反馈。负责测试当前连接、忽略过期测试结果，以及单独保存主窗口尺寸。 |
| [src/views.py](../src/views.py) | 历史窗口与帮助窗口。历史表格将摘要行关联到完整记录，供复制、回填和删除使用。帮助正文在 `_help_sections()`，底栏负责版本检查和下载交互。 |
| [src/updates.py](../src/updates.py) | 查询 GitHub 正式版、比较版本、识别目录版安装，按附件名、大小和 SHA-256 选择及校验更新包，检查包内布局，并与更新助手交接。 |
| [src/__init__.py](../src/__init__.py) | 将 `src` 标记为 Python 包，供各模块通过 `src.*` 导入。 |

## 扩展入口

| 变更 | 涉及的实现与验证 |
| --- | --- |
| 增加语种 | 在 `config.LANGUAGES` 添加稳定编号和显示名，补齐 `translator.py` 中百度与 DeepL 的语言映射。分别验证源语言、目标语言和旧历史回填。DeepL 的英语目标使用 `EN-US`。 |
| 接入翻译服务 | 兼容 Chat Completions 的服务可以直接使用现有 AI 配置。接入新协议时，在 `config.py` 定义默认字段，在 `translator.py` 实现客户端并接入工厂，在 `settings.py` 提供相应字段。多接口引擎通过 `ENGINE_API_OPTIONS` 关联接口与密钥。用测试连接和主窗口翻译验证同一组参数。 |
| 增加配置项 | 在 `DEFAULT_CONFIG` 定义默认值，数值范围沿用现有字段校验。明确由主窗口自动保存还是由设置表单提交。用缺少该字段的旧配置验证启动、保存和重开；字段改名时迁移有效旧值。 |

## 启动、构建与更新脚本

| 文件 | 负责什么 |
| --- | --- |
| [run.bat](../run.bat) | 在 Windows 双击运行源码，以仓库根目录为工作目录，优先使用项目虚拟环境的 `pythonw.exe`。 |
| [build.bat](../build.bat) | 管理构建用虚拟环境，在 `build/` 暂存 PyInstaller 产物，再替换 `dist/River Translate/` 下的 EXE 和运行文件，保留已有用户数据。替换失败时尝试恢复上一份运行文件。 |
| [package_release.py](../package_release.py) | 由 `build.bat release` 调用。检查目录版必需文件，封装 ZIP 并输出路径、字节数和 SHA-256。附件名规则与应用更新共用。 |
| [assets/apply-update.ps1](../assets/apply-update.ps1) | 随 Windows 目录版分发。收到安装许可后替换 EXE 和 `_internal/`，启动新版并等待确认。若新版提前退出，尝试恢复旧文件。 |

## 文档、资源与仓库文件

| 文件 | 用途 |
| --- | --- |
| [README.md](../README.md) · [docs/guides.md](guides.md) | README 介绍软件特色、下载和首次翻译。使用指南详述操作、设置、API 获取、本地数据和故障处理。 |
| [docs/architecture.md](architecture.md) · [CONTRIBUTING.md](../CONTRIBUTING.md) · [AGENTS.md](../AGENTS.md) | 本文定位实现与资源。贡献指南记录开发、验证和发布步骤。智能体维护约定规定修改边界、须保留的行为和每轮提交要求。 |
| [assets/app.svg](../assets/app.svg) · [assets/app.ico](../assets/app.ico) · [docs/images/app.png](images/app.png) | SVG 是可编辑的矢量标志，用于 README。ICO 包含多个尺寸，用于 Windows 窗口、EXE 和随包资源。PNG 是原始图标参考。 |
| [主窗口截图](images/homepage.png) · [引擎设置](images/setting.png) · [通用设置](images/general.png) · [历史窗口](images/history.png) | 主窗口截图用于 README，其余三张供使用指南对照。 |
| [LICENSE](../LICENSE) · [.gitignore](../.gitignore) | MIT 许可正文与版权声明随包分发。Git 忽略规则排除个人数据、虚拟环境、缓存和本地构建产物。 |

## 本地生成的文件

- `user_data/` 保存 `config.json`、`history.json` 及各自的 `.lock` 文件。源码版以仓库根目录为基准，打包版以 EXE 所在目录为基准。迁移方法见[更新与迁移](guides.md#更新与迁移)。
- `.venv/` 存放构建环境，`build/` 存放可重新生成的中间文件，`dist/` 存放可运行程序和发布附件。构建命令及附件命名见[构建与发布](../CONTRIBUTING.md#构建与发布)。
