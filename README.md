# <img src="assets/app.svg" alt="" width="34"> River Translate

River Translate 是一款专注于**纯文本翻译**的轻量桌面工具。小巧的窗口采用极简布局，原文在上，译文在下。点击图钉即可置顶，把它放在网页或文档旁，边读边看译文。

**[阅读使用指南](docs/guides.md)**，了解[按钮、快捷键与使用细节](docs/guides.md#输入与语言)，按步骤[获取并填写各引擎的 API 密钥](docs/guides.md#引擎配置)，或在[常见问题](docs/guides.md#常见问题)里查找解决办法。

## 软件特色

- **复制即译，译后复制。** 在 Windows 上开启「复制即译」，从网页或文档中复制一段文字，译文就会出现在小窗口里。需要把译文用到别处时，还可开启「译后复制」，翻译完成后直接粘贴。这两个选项可以独立使用。
- **边写边译。** 开启「自动翻译」，停止输入后就会翻译，等待时间可自行调整。默认的「自动中英」会根据原文选择译成中文或英语，也可以手动指定目标语言。
- **灵活切换引擎。** 默认使用无需密钥的谷歌免费翻译，也支持 Google Cloud、百度翻译和 DeepL。两个自定义 AI 配置可分别接入兼容 OpenAI Chat Completions 的服务，在主窗口即可切换。
- **自定义 AI 翻译要求。** 可为每套 AI 配置指定领域、风格、术语或格式。例如，一套用于技术手册，要求「保留型号、单位和编号」，另一套用于客户邮件，要求「语气礼貌自然」。

![主窗口，上方输入原文，下方查看译文](docs/images/homepage.png)

## 下载与首次翻译

1. 打开 GitHub 正式版页面，在 **Assets** 中下载文件名以 `windows-x64.zip` 结尾的 Windows 目录版。[下载正式版](https://github.com/River-Du/River-Translate/releases/latest)
2. 将 ZIP 完整解压到可写的文件夹，双击其中的 `River Translate.exe`。EXE 和同目录的 `_internal/` 需要放在一起。
3. 在「原文」框输入 `Good morning.`，按 `Enter` 翻译，在下方查看中文译文。输入时按 `Shift+Enter` 换行。部分网络访问谷歌翻译需要代理。

在线翻译会将原文发给所选服务。复制密码或密钥前，请先关闭「复制即译」。

以后可在「帮助」中点击「检查更新」。Windows x64 目录版支持下载新版并重启，原有设置和历史会随新版保留。[更新与迁移](docs/guides.md#更新与迁移)

## 从源码运行

使用带 tkinter 的 Python 3.8 或更高版本，在仓库根目录运行以下命令。应用只依赖标准库。Windows 也可以双击 `run.bat`。「复制即译」目前仅支持 Windows。

```shell
python -m src.main
```

## 工程与贡献

- **了解源码**　查找窗口、翻译引擎、配置、历史和更新助手分别由哪些文件负责。[工程结构](docs/architecture.md)
- **参与维护**　报告问题、验证修改、提交代码或构建发布包。[贡献指南](CONTRIBUTING.md)

项目采用 [MIT 许可证](LICENSE)。
