# <img src="assets/app.svg" alt="" width="34"> River Translate

River Translate 是一款轻量桌面翻译工具。阅读外文时，可以在网页或文档里复制一段文字，直接在置顶的小窗口看译文。写作时，可以边输入边翻译。支持谷歌、百度、DeepL 和兼容 OpenAI Chat Completions 的 AI 服务。

## 下载与首次翻译

1. 打开 GitHub 正式版页面，在 **Assets** 中下载文件名以 `windows-x64.zip` 结尾的 Windows 目录版。[下载正式版](https://github.com/River-Du/River-Translate/releases/latest)
2. 将 ZIP 完整解压到可写的文件夹，双击其中的 `River Translate.exe`。EXE 和同目录的 `_internal/` 需要放在一起。
3. 在「原文」框输入 `Good morning.`，按 `Enter` 或点击「翻译」，在下方查看中文译文。默认的谷歌免费接口无需密钥，部分网络访问时需要代理。

![主窗口，上方输入原文，下方查看译文](docs/images/homepage.png)

**阅读时**，勾选「复制即译」，在其他窗口选中文字并按 `Ctrl+C` 即可查看译文。**写作时**，勾选「自动翻译」，停笔后即可查看译文。需要另起一段时按 `Shift+Enter`。在线翻译会将原文发给所选服务，复制密码等私密内容前请先关闭「复制即译」。

要换引擎，从主窗口左上角选择，再点击齿轮填写该服务的参数。Windows x64 目录版可在「帮助 → 检查更新」中升级。[引擎配置](docs/guides.md#引擎配置) · [更新与迁移](docs/guides.md#更新与迁移)

## 从源码运行

使用带 tkinter 的 Python 3.8 或更高版本，在仓库根目录运行以下命令。应用只依赖标准库。Windows 也可以双击 `run.bat`。「复制即译」目前仅支持 Windows。

```shell
python -m src.main
```

## 文档

- **使用和排错**　查看语言交换、剪贴板、AI 翻译要求和数据备份，也可按遇到的问题查找处理方法。[使用与开发指南](docs/guides.md)
- **了解源码**　查找窗口、翻译引擎、配置、历史和更新助手分别由哪些文件负责。[工程结构](docs/architecture.md)
- **参与维护**　报告问题、验证修改、提交代码或构建发布包。[贡献指南](CONTRIBUTING.md)

项目采用 [MIT 许可证](LICENSE)。
