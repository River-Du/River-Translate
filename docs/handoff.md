# River Translate 工程交接

## 从哪份代码接手

2026-12-02 交接时，GitHub 的 `main` 和正式版标签 `v1.6.1` 都指向 `3d23ea5`。请从本地 `main` 继续开发。它包含发布后的修改，涉及主窗口布局、设置页的接口密钥、剪贴板翻译和历史时间列。应用内的版本号仍为 `V1.6.1`。[正式版发布记录](https://github.com/River-Du/River-Translate/releases/tag/v1.6.1)

在仓库根目录运行以下命令，可以分别看到工作区状态、后续提交和改动范围。

```shell
git status --short --branch
git log --oneline v1.6.1..HEAD
git diff --stat v1.6.1..HEAD
```

在同一工作区接手可直接使用现有仓库。换电脑时，可用下面两条命令传递本地提交和标签。第一条在原仓库运行，第二条在接收方存放交接包的目录运行。未纳入 Git 的 `user_data/` 留在原机。

```shell
git bundle create ../River-Translate.bundle main --tags
git clone -b main River-Translate.bundle River-Translate
```

从交接包克隆后，`origin` 指向本地包。需要连接 GitHub 时，在新仓库运行 `git remote set-url origin https://github.com/River-Du/River-Translate.git`。

## 启动一份独立的源码

在仓库根目录用 PowerShell 执行以下命令。它会复制当前工作区的源码和资源，包括尚未提交的修改。应用会在临时副本中创建自己的 `user_data/`，可直接验证保存、删除和清空操作。

```powershell
$check = Join-Path $env:TEMP ("River-Translate-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $check | Out-Null
Copy-Item -LiteralPath src,assets -Destination $check -Recurse
python (Join-Path $check 'src/main.py')
```

## 按改动验证

在仓库根目录运行 `python -m compileall -q src`，再按改动范围在临时副本中验证。

| 改动范围 | 怎样检查 |
| --- | --- |
| 翻译调度 | 开启“自动翻译”，提交一段原文，在返回前换成另一段。最后应显示新原文的译文。点“终止”后，迟到的结果也应被忽略。可用 `unittest.mock` 控制 `TranslationRequest.translate` 的完成顺序。 |
| 剪贴板 | 在 Windows 同时开启“复制即译”和“译后复制”。翻译时复制第二段原文，应接着翻译这一段。把译文粘贴到其他应用时，不应再次触发翻译。打开设置后复制文字，关闭设置，从下一次复制开始应恢复翻译。 |
| 设置与存储 | 在 DeepL Free 和 Pro 各填一个测试值，切换、保存并重新打开，两个值都应保留。测试连接期间编辑参数，旧结果应失效。向 `ConfigManager(path)` 传入损坏的临时配置，确认保存失败后原文件仍完整。 |
| 历史与布局 | 连续回填两条记录，在原文框按一次 Ctrl+Z，应回到上一条原文。删除单条，再将上限设为 0，已有记录仍可查看。拖动表头分隔线再拉宽窗口，应只有原文列随窗口变宽。 |
| 翻译接口 | 可用本地 HTTP 服务返回正常译文、带错误说明的 JSON 和 HTML 网页，分别核对译文及错误提示。 |
| 构建 | 在含空格和括号的临时路径分别构建目录版和单文件版，切换前后核对 `user_data/` 中的测试数据。若中断在运行时已移动、EXE 尚未替换时，重跑脚本应先恢复旧运行时。 |
| 更新 | 源码和单文件版发现新版时，“主页”和“打开下载页”应能分别打开项目首页和对应发行版。“下载并重启”、取消下载及重启后保留数据，用临时解压的 Windows x64 目录版验证。 |

验证布局时，在临时副本中启动真实的 `TranslatorApp`。用 `winfo_*` 和 `Treeview.column()` 读尺寸，直接调用按钮的 `invoke()` 和页签的 `select()`。需要核对外观时查看测试窗口的 PNG 截图，截图依赖只在开发验证时使用。

核对用户操作可查[使用说明](../README.md)，定位代码可查[工程结构与文件职责](architecture.md)。构建命令、发行包命名和数据兼容约定见[维护约定](../AGENTS.md)。
