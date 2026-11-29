<p align="center">
  <img src="https://img.shields.io/badge/Python-3.8+-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Platform-Windows-0078D6?logo=windows&logoColor=white" alt="Platform">
  <img src="https://img.shields.io/badge/Dependencies-zero-success" alt="Dependencies">
  <img src="https://img.shields.io/badge/License-MIT-green" alt="License">
</p>

<h1 align="center">River Translate</h1>

<p align="center">
  轻量、简洁、开箱即用的 Windows 纯文本翻译工具。
</p>

<p align="center">
  <img src="assets/app.svg" alt="River Translate" width="20%">
</p>

## 快速开始

从 GitHub 发布页下载 Windows 压缩包，完整解压，双击 `River Translate.exe`。目录版需要将 `_internal` 与 EXE 放在一起。[下载正式版](https://github.com/River-Du/River-Translate/releases/latest)

首次使用可直接选择谷歌免费接口。在“原文”框输入文本，默认停顿 1 秒后自动翻译，也可按 `Enter` 或点击“翻译”。翻译时，原文会发送到所选服务。

如果从源码运行，请安装带 tkinter 的 Windows Python 3.8 或更高版本，然后双击 `run.bat`。也可在项目根目录执行 `python src/main.py`。应用仅依赖 Python 标准库。

## 界面预览

<p align="center">
  <img src="docs/images/homepage.png" alt="主界面" width="70%">
</p>

<p align="center">
  <img src="docs/images/setting.png" alt="设置界面" width="45%">
  &nbsp;&nbsp;
  <img src="docs/images/history.png" alt="翻译历史" width="45%">
</p>

## 日常操作

| 操作 | 效果 |
| --- | --- |
| `Enter` | 在原文框中立即翻译。 |
| `Ctrl + Enter` 或 `Shift + Enter` | 在原文中换行。 |
| `Esc` | 空闲时清空原文和译文。翻译中终止等待，忽略随后返回的结果，服务端可能仍会处理请求。 |
| `⇄` | 交换语言方向，“自动检测”和“自动中英”随位置切换。有译文时将它移入原文框，清空译文框。 |
| 复制即译 / 译后复制 | 分别控制复制新文本时翻译、翻译成功后复制译文。设置窗口打开期间暂停监听剪贴板。 |
| 历史 | 双击记录可恢复原文、译文、语言和引擎。选中后点“删除”或按 `Delete` 删除单条，“清空历史”删除全部。 |
| 图钉 / 分隔条 | 点击图钉切换置顶，拖动两框之间的分隔条调整高度。 |

可选中文、英语、日语、韩语、法语、德语、俄语、西班牙语和阿拉伯语。目标选“自动中英”时，每个汉字计 3 票，其他字母各计 1 票。汉字票数过半译为英语，其余情况译为中文。数字、空格和标点不计票。

在帮助页点击“检查更新”，结果显示在底部。Windows x64 目录版找到可校验的更新包后，可打开“发布页”查看发行说明，或点击“下载并重启”。更新需要安装目录可写，请先关闭同一安装目录的其他窗口。

帮助页会显示下载百分比、解压和准备重启的进度。安装开始前，点击“取消更新”或关闭帮助页即可取消。下载失败后可以重新下载，也可以打开发布页手动升级。

源码版和单文件版仅检查版本并提供下载页。旧目录版首次升级到支持内置更新的版本，也需要手动下载：关闭程序，将新版完整解压到原目录，并保留 `user_data`。

下载、校验或启动更新助手失败时，当前程序仍可使用。新版主窗口初始化完成后才清理旧文件。若新版提前退出，助手会尝试恢复旧版。遇到断电或启动超时，可关闭所有窗口，将安装目录中残留的 `.river-update` 移到其他位置备份，再将正式目录版完整解压到原目录，保留原来的 `user_data`。

## 翻译引擎

| 引擎 | 需要填写的设置 |
| --- | --- |
| 谷歌翻译 | 免费接口可直接使用；Cloud Translation API 需要 API Key。免费接口不可用时可切换引擎。 |
| 百度翻译 | 通用翻译 API 的 AppID 和 SecretKey。 |
| DeepL | 按账号选择 Free 或 Pro，填写对应的 API Key。 |
| AI 1 / AI 2 | 可独立配置两个 OpenAI 兼容服务。填写 Base URL 和模型，按服务要求填写 API Key。 |

AI 1 默认预填 DeepSeek 和模型 `deepseek-flash`，已有配置沿用原值。Base URL 可填写服务根地址、以 `/v1` 结尾的地址或完整的 `/chat/completions` 接口地址。

“翻译要求”可留空，也可填写领域、语气、术语或格式要求，例如“使用医学术语”“语气自然，适合口播”或“保留 Markdown 格式，代码块原样保留”。

## 设置与本地数据

点击“保存”会应用所有设置页的修改，窗口保持打开。保存设置时保留当前译文，下次翻译使用新配置。关闭设置窗口可放弃尚未保存的修改。

| 通用设置 | 配置文件字段 | 默认值 | 可设范围 |
| --- | --- | --- | --- |
| 请求超时时间 | `request_timeout_seconds` | 30 s | 大于 0 的整数 |
| 自动翻译等待 | `auto_translate_delay_ms` | 1000 ms | 0–60000 ms，0 表示立即触发 |
| 剪贴检测间隔 | `clipboard_poll_ms` | 500 ms | 100–5000 ms |
| 历史记录上限 | `history_max_items` | 50 条 | 0–200 条，0 表示暂停记录，仍可查看和管理已有历史 |

各引擎可单独设置单次翻译的最大字数，默认为 5000，可设为 100–99999。服务端仍可能有自己的请求限制。

在“设置”中点击“配置文件”可打开 `user_data`。目录位于 EXE 旁，源码运行时位于项目根目录。

- `config.json` 保存配置，可能含 API Key。手动编辑前请关闭所有窗口。删除该文件可恢复默认配置。
- `history.json` 保存翻译文本。出现“历史未保存”时仍可复制当前译文，请检查文件格式及目录写入权限。

多个窗口共用配置和历史。不同配置项分别合并，同一项以最后一次保存为准。升级时会补齐缺少的配置项。配置文件无法解析时，程序使用默认配置启动，并保留原文件供修复。

## 开发与打包

在项目根目录执行 `python -m unittest discover` 运行回归测试。如果双击 `run.bat` 没有反应，可在终端执行 `python src/main.py` 查看报错，并检查 Python 和 `pythonw` 是否已加入 PATH。

运行 `build.bat` 默认生成目录版，`build.bat onefile` 生成单文件版。脚本会在项目的 `.venv` 中安装或复用 PyInstaller，首次安装需要联网。打包支持 Python 3.8 及以上版本，PyInstaller 不支持 3.10.0。

构建产物位于 `dist/River Translate/`。脚本在构建成功后替换 EXE 和运行库，保留该目录已有的 `user_data`。源码模块与维护约定见 [AGENTS.md](AGENTS.md)。

## 许可

本项目使用 [MIT License](LICENSE)。
