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
| `Ctrl + Enter` 或 `Shift + Enter` | 在原文中换行。已有选区时用换行替换选中文字，可用 `Ctrl + Z` 撤销。 |
| `Esc` | 空闲时清空原文和译文。翻译中终止等待，忽略随后返回的结果，服务端可能仍会处理请求。 |
| `⇄` | 交换语言方向，“自动检测”和“自动中英”随位置切换。有译文时将它移入原文框，清空译文框。 |
| 复制即译 / 译后复制 | 分别控制复制新文本时翻译、翻译成功后复制译文。打开设置会暂停监听，关闭后从下一次复制开始。 |
| 历史 | 双击记录或选中后按 `Enter` 回填原文、译文、语言和引擎。按 `Delete` 或点“删除”移除选中记录，“清空历史”移除全部。 |
| 图钉 / 分隔条 | 点击图钉切换置顶，拖动两框之间的分隔条调整高度。 |

可选中文、英语、日语、韩语、法语、德语、俄语、西班牙语和阿拉伯语。目标选“自动中英”时，每个汉字计 3 票，其他字母各计 1 票。汉字票数过半译为英语，其余情况译为中文。数字、空格和标点不计票。

## 检查更新

在“帮助”底部点击“检查更新”。Windows x64 目录版找到可校验的更新包后，可在“发布页”查看发行说明。确认安装目录可写并关闭同一目录下的其他窗口，再点“下载并重启”。下载和解压期间可以取消，也可以关闭帮助页。

发现新版后，源码版、单文件版和缺少可校验更新包的目录版会提供“打开下载页”。从 V1.5.1 及更早版本升级到 V1.6 也需要手动下载。

手动升级时，关闭旧版并将新版完整解压到新目录，再把旧版的 `user_data` 复制到新 EXE 旁，即可沿用配置和历史。源码版更新时保留项目根目录的 `user_data`。

下载或校验失败后可以重试。更新助手会在新版成功启动后清理备份，新版提前退出时会尝试恢复旧版。若安装意外中断，保留旧目录中的 `.river-update` 备份，按上面的方法手动升级。

## 翻译引擎

| 引擎 | 需要填写的设置 |
| --- | --- |
| 谷歌翻译 | 免费接口可直接使用。Cloud Translation API 需要 API Key。免费接口不可用时可切换引擎。 |
| 百度翻译 | 通用翻译 API 的 AppID 和 SecretKey。 |
| DeepL | 按账号选择 Free 或 Pro，填写对应的 API Key。 |
| AI 1 / AI 2 | 可独立配置两个 OpenAI 兼容服务。填写 Base URL 和模型，按服务要求填写 API Key。 |

AI 1 默认预填 DeepSeek 和模型 `deepseek-flash`，已有配置沿用原值。Base URL 可填写服务根地址、以 `/v1` 结尾的地址或完整的 `/chat/completions` 接口地址。

“翻译要求”可留空，也可填写领域、语气、术语或格式要求，例如“使用医学术语”“语气自然，适合口播”或“保留 Markdown 格式，代码块原样保留”。

## 设置与本地数据

打开设置会取消正在倒计时的自动翻译。“测试连接”使用当前引擎页填写的参数和通用页的超时时间。点击“保存”会应用所有页签的设置，保留当前译文和设置窗口。保存期间仍可编辑，新改动需要再保存一次。关闭窗口会放弃未保存的修改。

| 通用设置 | 配置文件字段 | 默认值 | 可设范围 |
| --- | --- | --- | --- |
| 请求超时时间 | `request_timeout_seconds` | 30 s | 大于 0 的整数 |
| 自动翻译等待 | `auto_translate_delay_ms` | 1000 ms | 0–60000 ms，0 表示立即触发 |
| 剪贴检测间隔 | `clipboard_poll_ms` | 500 ms | 100–5000 ms |
| 历史记录上限 | `history_max_items` | 50 条 | 0–200 条，0 表示暂停记录，仍可查看和管理已有历史 |

各引擎可单独设置单次翻译的最大字数，默认为 5000，可设为 100–99999。原文中的空格和换行计入字数，提交翻译和保存历史时也会保留。服务端仍可能有自己的请求限制。

在“设置”中点击“配置文件”可打开 `user_data`。目录位于 EXE 旁，源码运行时位于项目根目录。

- `config.json` 保存配置，可能含 API Key。手动编辑前请关闭所有窗口。删除该文件可恢复默认配置。
- `history.json` 保存翻译文本。出现“历史未保存”时仍可复制当前译文，请检查文件格式及目录写入权限。

同一安装目录下的窗口共用配置和历史。每次保存只合并本窗口改动的字段，两个窗口都修改同一项时，后保存的改动生效。升级时会补齐缺少的配置项。配置文件无法解析时，程序使用默认配置启动，并保留原文件供修复。

## 开发与打包

在项目根目录执行 `python -m unittest discover` 运行回归测试。如果双击 `run.bat` 没有反应，可在终端执行 `python src/main.py` 查看报错，并检查 Python 和 `pythonw` 是否已加入 PATH。

运行 `build.bat` 默认生成目录版，`build.bat onefile` 生成单文件版。脚本会复用项目 `.venv` 中的 PyInstaller 6 或更高版本，需要安装或升级时才联网。打包支持 Python 3.8 及以上版本，PyInstaller 不支持 3.10.0。

构建产物位于 `dist/River Translate/`，重新打包会保留该目录已有的 `user_data`。发布 Windows x64 目录版时，只将 `River Translate/River Translate.exe` 和 `River Translate/_internal/` 压入 `River.Translate.<标签>.windows-x64.zip`，上传至对应的 GitHub 正式版。内置更新使用 GitHub 提供的 SHA-256 校验附件。

按文件查找实现和对应测试，可查阅[工程结构与文件职责](docs/architecture.md)。修改代码和发布时的约定见 [AGENTS.md](AGENTS.md)。

## 许可

本项目使用 [MIT License](LICENSE)。
