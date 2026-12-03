# <img src="assets/app.svg" alt="" width="34"> River Translate

River Translate 是一款轻量桌面翻译工具。你可以边输入边翻译，也可以让窗口置顶，在网页或文档中复制一段文字，直接查看译文。支持谷歌、百度、DeepL 和兼容 OpenAI 接口的 AI 服务。

## 下载与首次翻译

1. 在正式版的 **Assets** 中下载 Windows x64 程序包，文件名以 `windows-x64.zip` 结尾。`Source code` 是供开发者使用的源码。[下载正式版](https://github.com/River-Du/River-Translate/releases/latest)
2. 把 ZIP 完整解压到「文档」等可写文件夹，双击 `River Translate.exe`。以后要移动程序，直接移动整个文件夹即可保留运行文件、设置和历史。
3. 默认的谷歌免费接口无需密钥。在「原文」框输入 `Good morning.`，按 `Enter` 或点击「翻译」，即可在下方看到中文译文。部分网络访问谷歌需要代理。

![主窗口，上方输入原文，下方查看译文](docs/images/homepage.png)

**阅读文档**时，勾选「复制即译」，在其他窗口选中文字并按 `Ctrl+C`，即可查看译文。**写作**时，勾选「自动翻译」，停止输入后即可看译文。要在原文中换行，按 `Shift+Enter`。在线引擎会收到原文，复制密码或密钥前请先关闭「复制即译」。

## 从源码运行

使用带 tkinter 的 Python 3.8 或更高版本，在仓库根目录运行以下命令。Windows 也可以双击 `run.bat`。「复制即译」目前仅支持 Windows。

```shell
python -m src.main
```

应用使用 Python 标准库和 Tk。源码在 `src/`，随程序分发的资源在 `assets/`，设置和翻译历史保存在本地的 `user_data/`。

## 文档

- 选择语言、配置 API、设置 AI 翻译要求、迁移数据或排查问题，见[使用与开发指南](docs/guides.md)。
- 查找窗口、翻译客户端、数据存储和更新程序的实现，见[工程结构与文件职责](docs/architecture.md)。
- 报告问题、验证改动或准备正式发布，见[贡献指南](CONTRIBUTING.md)。

项目采用 [MIT 许可证](LICENSE)。
