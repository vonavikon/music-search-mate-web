[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE) [![Tests](https://github.com/vonavikon/music-search-mate-web/actions/workflows/tests.yml/badge.svg)](https://github.com/vonavikon/music-search-mate-web/actions/workflows/tests.yml) [![Telegram 机器人](https://img.shields.io/badge/bot-music--search--mate-0071e3)](https://github.com/vonavikon/music-search-mate-bot) [![VirusTotal](https://img.shields.io/badge/VirusTotal-62%2F62_clean-brightgreen)](https://www.virustotal.com/gui/file/62b054cbe40165b0a5c5db003c23d71e658a552c6e67bcc01c2c0d37915035d2)

# Music Search Mate Web

[Русский](README.ru.md) · [English](README.md) · [Español](README.es.md) · [Français](README.fr.md) · **简体中文**

一个网页应用，能根据大白话描述找到歌曲：一句歌词、一种心情、你在某部电影里听到它的那个场景。**在线站点：**[musicsearchmate.pro](https://musicsearchmate.pro) · **Telegram 机器人：**[@music_search_mate_bot](https://t.me/music_search_mate_bot)

![录屏：一段大白话描述变成搜索词，选出最佳候选，打开带歌词的曲目卡，歌曲在固定播放器里播放](docs/how-it-works.gif)

*约 45 秒录屏，无声音，界面为英文。一个请求经过四步（读懂、搜索、选择、填卡片）。然后“Nope”从同一个候选池里取下一个，“Yes”把这首歌放进队列，“Find similar”从卡片上的曲目开始一次新的搜索。[MP4，完整帧率](docs/how-it-works.mp4)。*

> an upbeat song from the morning run scene
> песня из рекламы, где парень бежит за автобусом
> something like Moby - Porcelain

答案是一张曲目卡：歌名、歌手、封面、歌手简介、关于这首歌的一个冷知识，以及歌词（如果有的话）。整首歌在固定于页面底部的播放器里播放，带标签的完整文件可以下载。

## 它是什么

Music Search Mate 是一个录音作品的搜索引擎。它自己不保存曲库：你描述一首歌，它去公开平台搜索（先搜 YouTube，YouTube 结果太少时再搜 SoundCloud），用找到的内容拼出答案。[Telegram 机器人](https://github.com/vonavikon/music-search-mate-bot)在聊天里做的是同一件事。本仓库是网页版，两者共用 `services/` 里的搜索引擎。

没有个人账号，也没有口味画像。在搜索框里输入的每个新请求都从头开始一次新的搜索；只有“Nope”链条记得你否掉过什么。

## 它能做什么

- **按描述搜索。** 语言模型把你的话变成搜索词；yt-dlp 先搜 YouTube，结果太少再搜 SoundCloud；第二次模型调用选出最佳候选。
- **按链接搜索。** 把 YouTube、SoundCloud、Bandcamp 或 VK 的曲目链接粘进搜索框，直接打开曲目卡（VK 视频链接也可以；`vk.com/audio` 链接会被拒绝）。
- **会反问的搜索。** 一个请求能有多种理解时，网站会追问一句，而不是瞎猜。
- **继续找。** “Nope”换下一个候选，并记住你否掉了什么。“Find similar”从卡片上的曲目出发再搜。“Fun fact”讲一个关于这首歌的冷知识。
- **“Surprise me”。** 骰子按钮发一条现成的请求（共 38 条：曲风、乐器、场景、地区、来源或“听起来像”），配一首事先核实过、确实存在且能播放的歌。
- **播放器和队列。** 你标为“Yes”的每首歌都进入队列，在固定播放器里一首接一首地放。歌词带时间轴时，当前行会跟着播放走。
- **分享。** 曲目卡可以通过链接打开，`/t/<videoId>`，在聊天软件里带预览图。
- **下载。** 音频存成 `.m4a` 文件，带歌手、歌名、专辑标签和封面。默认每个 IP 每天 30 次下载。
- **两种语言。** 俄语和英语，在页头切换。

## 搜索是怎么工作的

一个请求经过四步。

1. **读懂请求。** 语言模型把你的话变成一份搜索计划：请求的类型（一首具体的歌、一种心情、某部电影、游戏或广告里的歌，还是“和这首很像的”）、它指向的歌手和歌曲，以及几条按人们给视频起标题的习惯写的搜索词。一句歌词会加引号放进去。链接则跳过这一步。
2. **搜索。** yt-dlp 在 YouTube 上执行这些搜索词，返回每条搜索词的靠前结果。三条搜索词同时进行；候选池里的不同曲目够多时（约 48 首）引擎就停下。YouTube 给的太少时，再查 SoundCloud。
3. **选择。** 第二次模型调用把候选和请求作比较（标题、频道、时长、播放量），选出一首，并用一句话说明理由。候选不分上下或把握不大时，网站会反问。有多个正规版本时（原版、现场、重制），它给出一个列表。
4. **填卡片。** 这首歌补上封面、专辑和时长。歌手简介和相似歌手来自 Last.fm。歌词来自 LRCLIB，有才显示。“Fun fact”在你点的时候由一个带网页搜索的模型去查。音频由 yt-dlp 从来源获取（必要时 ffmpeg 把它封装成 `.m4a`，不重新编码），下载时生成一个带标签的 `.m4a`。

第一个答案之后：

- “Nope”从同一个候选池里取下一个，你否掉的歌不会再回来。
- “Find similar”从卡片上的曲目开始一次新的搜索。
- “Yes”把这首歌放进队列。
- 在搜索框里输入的新请求从头开始搜索：不沿用上一个请求的语境。

没有 LLM 密钥时，第一步和第三步跳过：网站做普通搜索，把原始候选列表给你，并标明这是备用路径。

重复的请求很便宜：搜索结果、元数据和歌词都有缓存，缓存还能和一个机器人实例共用。

## 代码结构

```
浏览器
  │  GET /api/search/stream (SSE)
  ▼
FastAPI  web/app.py        路由、限额、会话、防滥用
  │      web/pipeline.py   曲目卡：元数据、候选池
  ▼
引擎     services/         与 Telegram 机器人共用
         LLM 把描述变成搜索词，yt-dlp 搜索，
         Last.fm 补歌手简介和相似歌手，
         第二次 LLM 调用排序
  │
  │  曲目卡、候选和进度以 SSE 事件推送
  │  音频：GET /api/stream/<id> (yt-dlp, ffmpeg)   下载：GET /api/download/<id>
  ▼
前端     web/static/       纯 JavaScript，无需构建
```

`web/` 里其余是辅助模块：搜索结果、已解析链接和元数据的缓存，工作量证明和陷阱，事件存储，分享卡的图片。前端是几个不需要构建的普通脚本：`app.js` 承载搜索界面，其余几个负责主题、音效、背景和信息页。

## 运维

- **防滥用。** 按地址和按会话的小时限额，对被标记的访客要求工作量证明，以及对整个进程的小时上限；每个限额都是环境变量。
- **可观测性。** 本地 SQLite 统计，标识符加盐（搜索事件保留 90 天，“Yes”和“Nope”反应保留 180 天），可选 Google Analytics 4 和 Langfuse 链路追踪，给运维者使用的 Prometheus 指标（默认只有 localhost）。

## 从源码运行

需要 Python 3.12+、ffmpeg 和 [deno](https://deno.com) 在 PATH 里。deno 是 yt-dlp 用来解 YouTube n-challenge 的 JavaScript 运行时。

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r web/requirements.txt
cp web.env.example .env      # 应用从项目根目录读取 .env
python -m uvicorn web.app:create_app --factory --port 8780
```

打开 <http://127.0.0.1:8780>。

### 用 Docker

```bash
cp web.env.example web.env
mkdir -p data temp && chown -R 10001:10001 data temp   # 容器以 uid 10001 运行
docker compose up -d --build
```

多数系统上 `chown` 需要 `sudo`。

要放到公网域名下，请在前面加上你自己的 HTTPS 反向代理（见 `docker-compose.yml` 里的说明）。

### 密钥

全部可选，网站一个都不配也能启动：没有 LLM 密钥时退回普通搜索。

- `BOTHUB_API_KEY`：兼容 OpenAI 的 LLM 网关的密钥。网关地址由 `BOTHUB_BASE` 指定（默认 `https://openai.bothub.chat/v1`），搜索用 `LLM_MODEL`，冷知识用 `LLM_MODEL_SONAR`。
- `LASTFM_API_KEY`：歌手简介、相似歌手和“Find similar”搜索。没有它，卡片只显示搜索找到的内容。
- `LANGFUSE_HOST`、`WEB_LANGFUSE_PUBLIC_KEY`、`WEB_LANGFUSE_SECRET_KEY`：可选的链路追踪。
- `WEB_GA4_MEASUREMENT_ID`、`WEB_GA4_API_SECRET`：可选的 Google Analytics 4。
- `MSM_CACHE_TOKEN`：与一个机器人实例共用的元数据缓存（`services/cache_api.py`），可选。它的地址由 `MSM_CACHE_URL` 指定，默认 `http://127.0.0.1:8090`。

每个限额也都是环境变量：每小时搜索次数（`WEB_RATE_LIMIT_PER_HOUR`，默认 3）、每天下载次数（`WEB_DOWNLOAD_DAILY_LIMIT`，30）、每日冷知识限额、音频和歌词的限额、音频池大小（`WEB_AUDIO_POOL_MB`，500）。整个进程的上限同样由环境变量设置：滑动一小时内的搜索、按链接打开卡片、歌词、音频准备和冷知识上下文查询次数（`WEB_SEARCH_GLOBAL_PER_HOUR`、`WEB_RESOLVE_GLOBAL_PER_HOUR`、`WEB_LYRICS_GLOBAL_PER_HOUR`、`WEB_STREAM_PREP_GLOBAL_PER_HOUR`、`WEB_FACT_CONTEXT_GLOBAL_PER_HOUR`），以及每天 sonar 调用次数（`WEB_FACT_GLOBAL_DAILY_LIMIT`）和面向所有访客的每天 LLM 搜索次数（`GLOBAL_DAILY_SEARCH_BUDGET`，默认 1000）；0 表示关闭上限。`/metrics`（给运维者的 Prometheus 指标）只回应 `WEB_METRICS_ALLOW` 里的地址（默认 localhost）；用 Docker 时把容器网络的网关地址加进去。

## 测试

网站的测试在 `tests/` 里，离线运行：外部服务用模拟替代，测试套件拒绝任何真实网络连接，所以不需要密钥。

```bash
pip install -r requirements.txt -r web/requirements.txt -r requirements-dev.txt
python -m pytest tests/ -q
```

## 限制

搜索质量取决于 LLM 理解你的程度。yt-dlp 依赖 YouTube 的内部实现，所以 YouTube 一有变动，播放和下载可能失效，直到新版本修好。

这个服务是搜索工具，不是音乐库，它自己不发布任何内容：音频来自来源平台，版权归作者。为了播放和交付文件，服务器保存临时副本。搜索之后它会提前取回找到的那首歌，默认把文件保留 30 分钟，以防访客播放或下载。播放最多的歌在一个容量有上限的池子里活得更久（默认 500 MB），好让重复播放立刻开始。磁盘上其余的都是缓存：搜索结果、元数据、歌词和分享图。搜索过程中显示的封面来自一份预先生成的缓存（`web/static/artcache/`），它不在仓库里；没有它时会跳过这段动画。自建实例可以配上某个 YouTube 账号的 cookie 来避开机器人检测：`YTDLP_COOKIEFILE` 是 cookie 文件的路径，用 Docker 时该文件要放在挂载的 `data/` 或 `temp/` 目录下。YouTube 可能因此封掉该账号。

没有受支持的公开 API：HTTP 接口只服务网站自己的前端。

## 镜像与问题反馈

本仓库是只读镜像：每次发布后都会从私有源码重新生成，因此拉取请求无法直接合并（维护者会阅读每一个请求，并把合适的改动移植过去）。欢迎在 [Issues](https://github.com/vonavikon/music-search-mate-web/issues) 中报告问题。如果找错了歌，请附上你的查询、得到的歌曲和你想要的那首。安全问题请通过[联系页面](https://musicsearchmate.pro/contact)私下告知，不要公开提 issue。

## 许可证

描边图标来自 [Feather](https://feathericons.com)（MIT），服务商标记来自 [Simple Icons](https://simpleicons.org)（CC0）；详见 `THIRD_PARTY_LICENSES.md`。

MIT。本项目与 YouTube、SoundCloud、Bandcamp、VK、Last.fm、LRCLIB、MusicBrainz、Telegram、GitHub、LinkedIn 均无关联。
