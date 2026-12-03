# <img src="assets/app.svg" alt="" width="34"> River Translate

River Translate 是一款桌面文本翻译工具，支持谷歌、百度、DeepL 和兼容 OpenAI 接口的 AI 服务。勾选「复制即译」后，在网页或文档中复制文字，就能在翻译窗口看到译文。

## 下载与首次翻译

1. 在发布页的 **Assets** 中下载文件名以 `windows-x64.zip` 结尾的压缩包。[下载正式版](https://github.com/River-Du/River-Translate/releases/latest)
2. 将压缩包完整解压到「文档」等文件夹，再双击其中的 `River Translate.exe` 启动。
3. 默认的谷歌免费接口无需密钥。在「原文」框输入 `Good morning.`，点击「翻译」或按 `Enter`，即可在下方看到中文译文。

![主窗口，原文在上，译文在下](docs/images/homepage.png)

## 日常翻译

「⇄」左侧选择原文语言，可以保留「自动检测」。右侧选择译文语言，默认的「自动中英」会把以中文为主的原文译成英语，其余译成中文。点击「⇄」可交换方向，并把当前原文对应的译文放入原文框。如果已开始写下一段，交换时会保留新原文。

输入多段原文时，按 `Shift+Enter` 另起一段。长段落会随窗口宽度自动折行，复制时保留原有分段。误清原文后，可在原文框按 `Ctrl+Z` 找回。

- 勾选「自动翻译」，停止输入后就会开始翻译。
- 勾选「复制即译」，在其他应用中复制文字即可翻译。在线引擎会收到原文，复制密码或密钥前请先关闭此选项。
- 勾选「译后复制」，翻译完成后可直接粘贴译文。只需偶尔复制时，点击译文框上方的「复制」即可。

点击「历史」可查看以前的翻译。双击一条记录可找回当时的原文和译文，右键点击可单独复制原文或译文。[历史窗口示例](docs/images/history.png)

想暂停保存历史，可在「设置 → 通用」将「历史记录上限」设为 0，已有记录仍可查看。[通用设置示例](docs/images/general.png)

## 设置翻译引擎

使用 Google Cloud、百度、DeepL 或 AI 服务前，需要自行配置相应的 API。点击右上角的齿轮，在对应页签填写参数。可先点击「测试连接」，再点击「保存」，然后回到主窗口选择引擎。[设置窗口示例](docs/images/setting.png)

| 服务 | 在设置中填写什么 |
| --- | --- |
| Google Cloud | 在 Google Cloud 项目中启用 Cloud Translation API，再到「谷歌」页选择「Google Cloud」，填写该项目的 API Key。[Google Cloud 设置说明](https://docs.cloud.google.com/translate/docs/setup?hl=zh-cn) |
| 百度翻译 | 填写百度翻译开放平台「通用文本翻译」提供的 `AppID` 和 `SecretKey`。[百度通用文本翻译](https://fanyi-api.baidu.com/product/11) |
| DeepL | 按 DeepL API 账户类型选择「DeepL Free」或「DeepL Pro」，填写对应的 API Key。[查找 DeepL API Key](https://developers.deepl.com/docs/getting-started/auth) |

### AI 翻译

「AI 1」和「AI 2」可各保存一套配置。「AI 1」已预填 DeepSeek 的服务地址和模型，填入自己的 API Key 即可试用。[DeepSeek 接入说明](https://api-docs.deepseek.com/zh-cn/)

使用其他兼容 OpenAI Chat Completions 的服务时，`Base URL` 填服务的 API 地址，也可直接填写以 `/chat/completions` 结尾的完整接口地址。`Model` 填模型 ID，`API Key` 按服务要求填写。`Provider` 是这套配置在主窗口中显示的名称。

「翻译要求」可以留空，也可以指定专业领域、语气、术语或格式。例如，翻译客户邮件可填写「语气礼貌自然，保留产品型号」。翻译技术手册可填写「使用机械工程术语，保留原文单位」。

## 更新与备份

点击右上角的问号，在帮助页点击「检查更新」。如果显示「下载并重启」，点击即可升级并保留设置和历史。若显示「打开下载页」，可前往发布页手动下载。

手动升级或换电脑时，先在「设置」中点击「配置文件」找到 `user_data` 文件夹。退出程序后，将整个文件夹复制到新版 `River Translate.exe` 旁。使用源码版时放在项目根目录。备份包含设置和翻译历史，也可能含有 API 密钥，请妥善保管。

## 常见问题

- **谷歌翻译连接超时怎么办？** 部分网络访问谷歌翻译可能需要代理。检查网络和代理设置后，可在「设置」的「谷歌」页点击「测试连接」，也可切换到其他已配置的引擎。
- **提示密钥无效或模型不可用怎么办？** 确认 API Key 与所选接口匹配。使用 AI 服务时，也请核对服务地址和账户支持的模型 ID。
- **长文翻译不完整怎么办？** 原文超出引擎字数上限时，请分段翻译。如果 AI 译文中途结束，可从缺失的段落继续翻译。
- **设置保存失败怎么办？** 点击设置页的「配置文件」打开数据目录，确认所在文件夹可写。如果手动编辑过 `config.json`，请检查 JSON 格式。需要恢复默认设置时，退出程序，将该文件改名备份，再启动程序。历史记录单独保存在 `history.json` 中。

## 从源码运行

使用带 tkinter 的 Python 3.8 或更高版本，在项目根目录运行以下命令。「复制即译」目前仅支持 Windows。

```shell
python -m src.main
```

项目采用 MIT 许可。[许可证](LICENSE) · [维护与打包说明](AGENTS.md)
