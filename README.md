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

## 简介

River Translate 是一款 Windows 桌面翻译工具，适合查词、翻译段落或在阅读时随手复制即译。可以直接使用 EXE，也可以用 Python 和 tkinter 从源码运行。

## 界面预览

<p align="center">
  <img src="docs/images/homepage.png" alt="主界面" width="70%">
</p>

<p align="center">
  <img src="docs/images/setting.png" alt="设置界面" width="45%">
  &nbsp;&nbsp;
  <img src="docs/images/history.png" alt="翻译历史" width="45%">
</p>

## 功能特性

- **多翻译引擎**：支持谷歌翻译、百度翻译、DeepL、自定义 AI 1、自定义 AI 2。
- **开箱即用**：谷歌免费接口无需配置即可尝试使用。
- **自动语言处理**：源语言支持自动检测，目标语言支持自动中英。
- **自动翻译**：默认停止输入 1 秒后翻译，可在「设置 → 通用」调整等待时间。
- **复制即译**：检测到新的剪贴板文本后自动填入并翻译。打开设置时暂停，关闭后从下一次复制开始监听。
- **译后复制**：翻译完成后可自动复制结果。
- **历史记录**：记录自动去重，双击可恢复原文、译文、语言选项和引擎。选中记录后点击“删除”或按 `Delete` 可删除该条，点击“清空历史”可删除全部记录。
- **窗口置顶**：主窗口可保持在其他窗口上方。
- **轻量实现**：源码运行仅使用 Python 标准库。

## 快速开始

### 方式一：下载 EXE 使用（推荐）

从项目发布页下载 Windows 版本。目录版请完整解压，保持 `_internal` 与 `River Translate.exe` 在同一目录，然后双击 EXE。单文件版可直接运行。两种方式都无需安装 Python。[下载发行版](https://github.com/River-Du/River-Translate/releases)

首次运行会在 EXE 旁创建 `user_data/config.json`，首次保存历史时再创建 `history.json`。升级时保留这个目录，就能保留配置和历史。

### 方式二：源码运行

源码运行需要：

- Windows
- Python 3.8 或更高版本

源码运行不需要安装第三方 Python 包。

双击运行：

```bat
run.bat
```

`run.bat` 使用 `pythonw` 启动程序，不会显示控制台窗口。

也可以在命令行运行：

```bat
python src\main.py
```

源码运行时，`user_data` 位于项目根目录。要运行回归测试，在项目根目录执行 `python -m unittest discover`。

## 使用说明

点击主窗口右上角的帮助按钮，在帮助页选择“检查更新”。检查结果显示在帮助页底部，发现新版时点击“打开下载页”即可前往 GitHub。升级时先关闭程序，将新版解压到原目录，并保留 `user_data`。

在主窗口选择引擎，在“原文”框内输入文本，按 `Enter` 或点击“翻译”。默认启用自动翻译，连续输入时会等到停顿后再发起请求。

| 操作 | 说明 |
| --- | --- |
| 原文框内按 `Enter` | 执行翻译 |
| 原文框内按 `Ctrl + Enter` 或 `Shift + Enter` | 插入换行 |
| `Esc` | 空闲时清空原文和译文。翻译中终止等待，已发出的请求可能仍在服务端执行，随后返回的结果会被忽略。 |
| `⇄` 按钮 | 交换语言方向，自动选项随位置互换。有译文时将其移入原文框并清空译文框。尚无译文时保留原文。 |

可选语种包括中文、英语、日语、韩语、法语、德语、俄语、西班牙语和阿拉伯语。源语言还可选“自动检测”。

目标语言选“自动中英”时，每个汉字计 3 票，其他语言的字母各计 1 票。汉字票数超过总票数的一半时译为英语，其余情况（含平票）译为中文。数字、空格、标点和表情不计入。

## 翻译引擎

| 引擎 | 接口 | 是否需要配置 | 说明 |
| --- | --- | --- | --- |
| 谷歌翻译 | 免费接口 / Cloud Translation API | 免费接口不需要；Cloud 需要 API Key | 默认引擎。免费接口受网络环境影响较大。 |
| 百度翻译 | 通用翻译 API | 需要 AppID 和 SecretKey | 填写百度翻译开放平台的应用凭据。 |
| DeepL | Free API / Pro API | 需要 API Key | 按账号类型选择接口并填写对应密钥。 |
| 自定义 AI 1 / 2 | OpenAI 兼容接口 | Base URL 和 Model 必填，API Key 视服务而定 | 可接入 DeepSeek、MiMo、本地兼容服务等。 |

AI 1 默认使用 DeepSeek，预填模型名为 `deepseek-flash`。已有配置会保留原来的 Provider 和模型。

自定义 AI 的 Base URL 支持以下形式：

```text
https://example.com
https://example.com/v1
https://example.com/v1/chat/completions
```

程序会自动补齐到 Chat Completions 接口。设置中的“领域/风格”会加入系统提示词，用于控制专业术语和表达风格。

## 配置说明

点击“保存”会保存所有设置页的修改，窗口保持打开。当前译文会保留，下次翻译使用新设置。点击右上角 × 可放弃上次保存后的改动。

“设置 → 配置文件”在资源管理器中打开 `user_data`。手动编辑 `config.json` 前请先关闭所有程序窗口，改好后重新启动。要恢复默认配置，关闭所有窗口后仅删除 `config.json` 即可，历史记录保存在另一个文件中。

同时打开多个窗口时，每个窗口只保存自己修改的配置项。两个窗口修改同一项时，以最后一次保存为准。如果已有配置文件无法读取，程序会保留原文件，修复后即可重新保存。

升级后，程序会为旧配置补齐新增字段，修正类型或范围错误的值，并移除已废弃的字段。已有的有效引擎配置会保留。

多个窗口共用一份翻译历史。关闭窗口后，已提交的写入仍会完成。如果写入失败，译文上方会显示“历史未保存”，此时仍可复制译文。请检查 `history.json` 的内容及目录写入权限，修复后再试。

常用通用配置：

| 配置项 | 默认值 | 范围 | 说明 |
| --- | --- | --- | --- |
| `request_timeout_seconds` | `30` | 大于 0 | 翻译请求超时时间，单位秒。 |
| `auto_translate_delay_ms` | `1000` | `0` 到 `60000` | 停止输入后等待多少毫秒再自动翻译。继续输入会重新计时，设为 `0` 时立即触发。 |
| `clipboard_poll_ms` | `500` | `100` 到 `5000` | 剪贴板检测间隔，越小响应越快。 |
| `history_max_items` | `50` | `0` 到 `200` | 设为 `0` 暂停记录新译文，已有历史仍可查看、回填或删除。设回正数后恢复记录。 |

每个引擎都有独立的最大字数限制，默认 `5000`，可设为 `100` 到 `99999`。输入接近上限时，字数统计会变色提示。输入超过五位数时显示“超限/当前上限”，切换引擎时统计栏保持固定宽度。

## 打包为 EXE

项目提供 `build.bat`，用于通过 PyInstaller 打包 Windows 可执行程序。

打包可使用 Python 3.8 或更高版本，但不要使用 Python 3.10.0；该版本不受 PyInstaller 支持。源码运行不受此限制。

```bat
build.bat
```

直接运行 `build.bat` 默认使用 `onedir`。以下命令可以显式选择目录版或单文件版。

```bat
build.bat onedir
build.bat onefile
```

打包脚本会：

- 检查 `assets\app.ico` 和 `src\main.py` 是否存在。
- 复用或创建 `.venv`。
- 在 `.venv` 中检查或安装 PyInstaller。
- 清理临时 `build\` 目录，在其中生成新的打包结果。
- 构建成功后更新发布目录中的可执行文件和运行库，保留原有的 `user_data\`。

`onefile` 输出结构：

```text
dist\River Translate\
└── River Translate.exe
```

`onedir` 输出结构：

```text
dist\River Translate\
├── River Translate.exe
└── _internal\
```

## 项目结构

```text
River Translate\
├── assets\
│   ├── app.svg              # 矢量图标原稿
│   └── app.ico              # 应用和 EXE 使用的多尺寸图标
├── docs\
│   └── images\              # README 演示图片
├── src\
│   ├── config.py            # 默认配置、配置读写、历史管理
│   ├── file_tasks.py        # 后台文件操作队列
│   ├── translator.py        # 自动语言解析和翻译引擎实现
│   ├── updates.py           # 手动检查 GitHub 正式版
│   ├── views.py             # 设置、历史、帮助窗口和共用窗口布局
│   └── main.py              # 主窗口、翻译调度和应用入口
├── user_data\               # 本地运行数据，首次运行自动生成
├── tests\                   # 标准库 unittest 回归测试
├── build.bat                # PyInstaller 打包脚本
├── run.bat                  # 无控制台启动脚本
├── README.md
└── LICENSE
```

## 常见问题

<details>
<summary>user_data 是什么，可以删除或分享吗</summary>

`user_data` 保存本地配置和翻译历史，可能包含 API Key、接口地址、模型名和翻译文本。请不要误删，也不要分享给别人。

删除 `config.json` 会让程序下次启动时重新生成默认配置；删除 `history.json` 会清空翻译历史。
</details>

<details>
<summary>翻译内容会发送到哪里</summary>

翻译时，输入文本会发送到当前选择的翻译服务。不同引擎对应不同服务提供方，请根据文本敏感程度选择合适的引擎。
</details>
<details>
<summary>双击 run.bat 没反应</summary>

通常是 Python 未安装、未加入 PATH，或系统无法找到 `pythonw`。可以在命令行运行 `python --version` 检查 Python 是否可用。
</details>

<details>
<summary>谷歌免费接口不可用</summary>

谷歌免费接口不是正式付费 API，可能受网络环境、服务状态或访问限制影响。可以稍后重试，或切换到百度、DeepL、自定义 AI 等其他引擎。
</details>

<details>
<summary>百度、DeepL、自定义 AI 为什么不能直接用</summary>

这些服务需要对应平台的账号、API Key 或接口地址。请在设置窗口中填写并保存后再使用。
</details>

<details>
<summary>打包需要安装依赖吗</summary>

源码运行不需要第三方依赖。打包需要 PyInstaller，`build.bat` 会在 `.venv` 中自动检查并安装。首次安装需要能访问 Python 包索引。
</details>

## 许可

本项目使用 [MIT License](LICENSE)。
