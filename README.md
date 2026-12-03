# <img src="assets/app.svg" alt="" width="34"> River Translate

River Translate 是一款轻量桌面翻译工具。你可以边输入边翻译，也可以让窗口置顶，在网页或文档中复制一段文字，直接查看译文。支持谷歌、百度、DeepL 和兼容 OpenAI 接口的 AI 服务。

## 下载与首次翻译

1. 打开 GitHub 发布页，在 **Assets** 中下载文件名以 `windows-x64.zip` 结尾的 Windows 目录版。[下载正式版](https://github.com/River-Du/River-Translate/releases/latest)
2. 完整解压到「文档」等可写文件夹，双击其中的 `River Translate.exe`。
3. 默认的谷歌免费接口无需密钥。在「原文」框输入 `Good morning.`，按 `Enter` 或点击「翻译」，即可在下方看到中文译文。部分网络访问谷歌需要代理。

![主窗口，上方输入原文，下方查看译文](docs/images/homepage.png)

**阅读外部文档时**，勾选「复制即译」，在其他窗口选中文字并按 `Ctrl+C`。**写作时**，勾选「自动翻译」，停笔后即可看译文；需要另起一段时按 `Shift+Enter`。在线引擎会收到原文，复制密码或密钥前请先关闭「复制即译」。

## 从源码运行

使用带 tkinter 的 Python 3.8 或更高版本，在仓库根目录运行以下命令。Windows 也可以双击 `run.bat`。「复制即译」目前仅支持 Windows。

```shell
python -m src.main
```

应用使用 Python 标准库和 Tk。源码在 `src/`，随程序分发的资源在 `assets/`，设置和翻译历史保存在本地的 `user_data/`。

## 文档

- **使用与配置**：选择翻译方向、配置 API、设置 AI 翻译要求、找回历史、备份或排查问题。[使用与开发指南](docs/GUIDES.md)
- **了解实现**：追踪一次翻译，定位窗口、翻译客户端、后台任务和更新程序。[工程结构与文件职责](docs/architecture.md)
- **参与维护**：提出改进、验证界面改动、提交代码或准备正式发布。[贡献指南](CONTRIBUTING.md)

项目采用 [MIT 许可证](LICENSE)。
