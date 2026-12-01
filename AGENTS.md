# River Translate 维护约定

## 修改原则

- 应用只依赖 Python 标准库，界面优先使用 Tk 原生机制，风格与相邻代码一致。小功能若需要复杂补丁或偏离项目惯例，保留现有实现，向用户说明取舍。
- 修改前检查相近功能、调用方和已有用户数据。能共用的逻辑尽量复用，减少重复校验和多余抽象。
- README 面向使用者，帮助页提供可直接照做的操作说明。各文件的职责见[工程结构与文件职责](docs/architecture.md)。

## 运行与验证

源码需要带 tkinter 的 Python 3.8+，应用模块统一使用 `src.*` 导入。在仓库根目录运行以下命令可启动主窗口并查看报错。

```shell
python src/main.py
```

Windows 也可双击 `run.bat` 启动。验证设置保存或历史读写时，可在临时源码副本中操作，使用独立的 `user_data/`。

## 翻译与界面

- `main.py` 连接各窗口和服务。发布时一并更新 `APP_VERSION` 和 `APP_RELEASE_DATE`（YYYY-MM-DD）。主窗口、帮助和更新检查共用版本号。帮助正文与更新操作在 `views.py`，设置表单在 `settings.py`。
- 提交翻译前建立 `TranslationRequest`，固定本次请求的原文、语言、客户端和超时时间。只有当前请求可以交付译文。启动排队请求前重新核对原文。
- `WindowTasks` 在后台执行网络或文件操作，在 Tk 主线程处理回调。工作线程不得操作 Tk 控件或调用 `after`。关闭窗口时，让已接收的文件写入完成。
- 设置使用原生 `ttk.Notebook`，切换页签时保留草稿。测试连接读取当前引擎和超时，编辑参数或切换页签会使旧测试结果失效。保存时校验全部页签，写盘成功后应用提交时的快照。
- 打开设置或回填历史时取消待执行的自动翻译。复制即译在设置期间暂停，恢复时从当前剪贴板序号开始。译后复制前先检查有无待处理的新复制，程序自己的复制通过序号跳过。
- `TextPanes` 负责原文和译文的等量伸缩及两行最小高度。保留底栏优先布局以及翻译与终止的颜色反馈。工具栏使用原生 `Toolbutton` 显示图钉的选中状态，三个下拉框沿用 `ttk.Combobox` 的主题与选中反馈，历史表格的列宽拖动交给 `ttk.Treeview`。

## 配置、引擎与历史

- `DEFAULT_CONFIG` 定义字段、类型和默认值。`normalize_config()` 补齐缺项、修正无效值并移除旧字段，包括各引擎的子字段。重命名字段时迁移仍有用的旧值。
- 保存引擎和语言的稳定编号。Provider 名称须唯一。读取旧配置时修复重名，保存新编辑时在锁内检查合并结果，遇到重名则提示用户。回填旧历史时，未知编号回退到相应下拉框的第一项。
- 新增语种时更新 `LANGUAGES` 并核对百度、DeepL 的映射。谷歌直接使用配置中的语言编号，DeepL 的英语目标为 `EN-US`。
- 各引擎通过 POST 请求正文提交原文，避免长文本超出网址长度限制。谷歌免费接口和百度使用表单编码，其余接口使用 JSON。
- 新增引擎需同步默认配置、显示名称、客户端工厂和设置页签。多接口引擎在 `config.ENGINE_API_OPTIONS` 定义接口编号、名称和密钥字段，供配置校验和设置页共用。两个 AI 槽共用 `OpenAITranslator`，翻译要求沿用 `domain` 字段。
- 主窗口启动时先加载配置。后续配置和历史各用独立的有序任务队列。主窗口和设置页分别提交自己负责的字段，持锁合并到最新文件后原子替换。
- 历史的新增与单条删除从读取到替换全程持锁。需要向用户提示读取失败时使用 `get_all(raise_on_error=True)`。上限为 0 时暂停新增，保留已有记录。
- `BASE_DIR` 指向源码根目录或 EXE 所在目录，`RESOURCE_DIR` 定位随包资源。`user_data/` 可能含密钥和译文，保留在本地。

## 构建与发布

- Windows 下运行 `build.bat` 生成目录版（onedir），`build.bat onefile` 生成单文件版。脚本使用项目 `.venv` 和 PyInstaller 6+，打包解释器支持 Python 3.8+，排除 3.10.0。
- 构建在 `build/` 暂存，产物位于 `dist/River Translate/`。重新打包或切换模式时保留已有的 `user_data/`。
- Windows x64 目录版附件名为 `River.Translate.<tag>.windows-x64.zip`。ZIP 只含 `River Translate/River Translate.exe` 和 `River Translate/_internal/`，程序资源中包含项目的 `LICENSE`。发布前将 ZIP 解压到新目录，验证能启动。标签版本与 `APP_VERSION` 对应，更新器使用 GitHub 提供的 SHA-256，也识别旧附件名 `River.Translate.<tag>.zip`。
- 目录版随附 `assets/apply-update.ps1`。更新时使用当前安装的助手，收到安装许可并等到旧进程退出后替换文件，新版确认启动后清理备份。源码和单文件版通过发布页手动升级。
