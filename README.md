# asmr-as-code

[English](README.en.md)

**ASMR as code**：用 JSON 编排 ASMR，实时混音，用 HLS 推流，由人或 AI 通过 HTTP 命令实时控制。

音效段落、换工具、换边、人声、插话、一口吐气，全写成一份可以离线渲染、也可以实时推流的编排。人声落在耳边：用 KU100 人工头的近场 HRIR 做卷积；单耳素材的远耳有上限，听起来贴在一侧；整段混音可以过 PEQ 补偿耳机频响。

适合：
- 做互动 ASMR、AI 驱动推流的开发者：AI 读 `/state`，发 `POST /cmd`，就能边聊边换工具、换边、插一句话；
- 养 AI 角色的人：不管是“大肥鱼”这类自己运营账号的 AI 角色、AI 伴侣还是 agent，都能给它一副在耳边说话的声音，和一套它自己会操作的音效台（[skills/asmr](skills/asmr/SKILL.md)）；
- 做 AI 主播、LLM 直播的人：让 LLM 接管一场 ASMR 直播，看着聊天自己换工具、换边、插话、陪聊，推出来的是标准 HLS；
- 研究双耳和空间音频的人：引擎、HRIR、PEQ 都是能读的 Python；
- 做 ASMR 内容的人：用一份 JSON 排好一场，离线渲染出成品。

## 演示

戴耳机听：[中文演示](docs/media/demo.zh.m4a)（人声是 Kokoro 的 `zf_xiaobei`，一口东北味）、[英文演示](docs/media/demo.en.m4a)，各 90 秒。

**演示页**：[skywingjam.github.io/asmr-as-code/demo](https://skywingjam.github.io/asmr-as-code/demo/) 有一只布偶猫，拿工具蹭它的耳朵，或者点一句话让它自己来，猫底下会显示对应的那条命令；往下还能听完整的 90 秒演示，看声音在哪只耳朵。中英文都有。本地 clone 之后直接用浏览器打开 `docs/demo/index.html` 也能看（90 秒那段的数据由 `python -m tools.build_demo_page` 生成）。

**视频介绍**：[B 站 BV1drCEzuE6L](https://www.bilibili.com/video/BV1drCEzuE6L/)，约 2 分 45 秒，讲编排、插话、AI agent 现场操控和为什么听着像在耳边（视频里的角色立绘和 Claude 的配音素材不在本仓库，署名见视频简介）。

它们来自 `examples/` 里的两份编排，用仓库自带的素材（MTO KN 的音效片段 + Kokoro-82M 生成的人声）。自己渲染：

```sh
python -m asmr_as_code.simulate examples/scene.zh.json examples/out/demo.zh.wav --timeline examples/out/timeline.zh.json
```

一场里发生了什么：

| 时间 | 动作 |
|---|---|
| 0:00 | 开场白，左耳开始棉签 |
| 0:18 | **插入**一句话：语音一好就说，棉签不停 |
| 0:34 | **排队**换到右耳、换成小毛刷，换完说一句 |
| 0:54 | 停下，说一句，接一口右耳的吐气 |
| 1:05 | 双耳揉耳，收尾 |

`--timeline` 同时输出每个动作、每句话、每次插入的起止时间和耳朵（格式见 [docs/timeline-format.md](docs/timeline-format.md)），可以拿去做可视化。

## 快速开始

需要 Python 3.9+、numpy、scipy，以及外部程序 ffmpeg。

```sh
git clone https://github.com/SkywingJam/asmr-as-code.git
cd asmr-as-code
python -m pip install -e .            # 或者只装 numpy scipy
python -m unittest discover           # 测试只用合成素材，不需要音频设备
```

**离线渲染**一份编排：

```sh
python -m asmr_as_code.simulate examples/scene.en.json examples/out/demo.en.wav
```

**实时推流**默认提前准备开场和下一件工具，双轨和带台词的切换也会用到。首次使用或换过素材后，可以先运行一次下面的命令，生成本机的响度索引。没有索引时仍能播放，但可能要多等一次收笔。

```sh
python -m asmr_as_code.index_beds examples/catalog.mtokn.json
```

启动服务后，在另一个终端发命令，用浏览器打开返回的链接。开关与回退方法见[配置说明](docs/configuration.md#实时切换与响度索引)。

```sh
python -m asmr_as_code.server --catalog examples/catalog.mtokn.json --port 8000

curl -X POST localhost:8000/cmd -d '{"op":"open","tool":"swab","side":"L","say":{"clip":"../assets/voice/en-af_nicole/01.wav"}}'
curl -X POST localhost:8000/cmd -d '{"op":"say","mode":"insert","clip":"../assets/voice/en-af_nicole/03.wav"}'
curl -X POST localhost:8000/cmd -d '{"op":"side","side":"R"}'
curl -X POST localhost:8000/cmd -d '{"op":"end"}'
```

服务默认只听 `127.0.0.1`，`POST /cmd` 没有身份认证，按可信的本地调用方设计。

## 核心概念

- **素材清单**（[docs/catalog-format.md](docs/catalog-format.md)）：每种工具有哪些段、在哪只耳朵、响度怎么对齐；一段快播完时，引擎自动接同工具同侧的下一段。单次音效（比如一口吐气）单独列。
- **编排**（[docs/scenes-and-api.md](docs/scenes-and-api.md)）：离线是带时间的事件列表，实时是同一套命令走 HTTP。`open`、`bed`、`side`、`say`、`stop`、`resume`、`seq`、`end` 等。
- **排队和插入**：`say` 默认排队，等前面的动作做完再说；`mode: "insert"` 是插话，语音一好就说，不打断排着的动作。换工具、换边是“停顿换”：这一下做完，淡出，可选说一句，新段从一下的开头起。
- **人声的位置**：人声用 KU100 近场 HRIR 卷积，听起来在耳边；`side: "C"` 放在正前方（适合旁白）。说话时背景压低，落在接下来最安静的地方。`then` 可以在话后接一口吐气。
- **两个声音**：一场里可以有第二个声音，各占一只耳朵，轮流说话。
- **TTS 可以换**：接口是 `tts(text, voice) -> wav_path`。自带不出声的假实现（测试用）、Fish Audio（key 只从环境变量 `FISH_API_KEY` 读）和 Kokoro（可选依赖）。也可以全部用预先生成的音频（`clip`）。
- **推流**：混音领先墙钟 0.5 秒，每 0.1 秒一块，ffmpeg 编成 AAC、1 秒一段的 HLS，浏览器用原生 `<audio>` 播放。`/state` 看现场，`/events` 拉事件。

配置项见 [docs/configuration.md](docs/configuration.md)。

## 给 AI agent 用

`skills/asmr/` 是一个 Agent Skills 格式的 skill：`SKILL.md` 告诉 agent 怎么做一场 ASMR（挑音效、开场、插话、陪聊、看提醒、收尾），`asmr.py` 是它用的命令行脚本，只用 Python 标准库。

- Claude Code：把整个目录复制到项目的 `.claude/skills/asmr/`（或个人的 `~/.claude/skills/asmr/`）。
- 其他支持 Agent Skills 的工具（比如 Codex）：放进那个工具读 skill 的目录。
- 设好 `ASMR_URL` 指向推流服务，默认 `http://127.0.0.1:8000`。双人场次里另一个 agent 当第二个声音时，给它设 `ASMR_WHO=partner`（服务配置的第二个声音 ID）。

脚本也可以直接在终端用：`python3 skills/asmr/asmr.py --help`。

## 为什么要 PEQ

双耳渲染靠耳朵对高频细节的判断来定方位和远近，耳机自己的频响会在这一段叠上起伏。Engel 等人（2019）比较了按个人测的耳机补偿、通用的耳机补偿和不补偿：通用补偿比不补偿染色更少、整体质量更高、远近感更好；对不是按个人做的渲染（比如本项目用 KU100 人工头），通用补偿的效果和按个人测的接近。

所以引擎可以整段过一份 PEQ（Equalizer APO 格式的子集，见 [docs/peq-format.md](docs/peq-format.md)），用你耳机的公开测量配置就行。仓库里的 `examples/peq.txt` 只是格式示例，没有针对任何耳机。

- I. Engel, D. L. Alon, P. W. Robinson, R. Mehra, “The effect of generic headphone compensation on binaural renderings,” AES International Conference on Immersive and Interactive Audio, York, 2019.

## 素材处理脚本

`tools/` 里是做这类素材用得上的脚本：判断哪只耳朵在响（`sides`）、单次音效分组（`shot_groups`）、找吐气（`breathscan`）、测人声是不是耳语（`voicecheck`）、测 PEQ 削减频带的能量（`harsh`）、合成键盘和抽屉声（`kbd_synth`、`thud_synth`）、推流负载测量（`stream_load`）等。用法见 [docs/tools.md](docs/tools.md)。

## 素材与许可

代码用 [MIT License](LICENSE)。**MIT 不覆盖素材文件**，每份素材的来源和许可见 [ASSETS.md](ASSETS.md)：

- `assets/mtokn/`：YouTube 频道 [MTO KN](https://www.youtube.com/@jojokeiosu) 的音效片段。频道简介写着“音声の使用につきましては基本的にフリーですのでご自由に使っていただいてかまいません。” 按原作者的说明使用；商用或单独转发这些素材，请先联系原作者。这些片段只由程序原样播放，没有被用来训练任何生成式模型；原作者如果不希望它们出现在这里，开 issue 告诉我们就会移除（详见 [ASSETS.md](ASSETS.md)）。
- `assets/voice/`：Kokoro-82M（Apache-2.0）生成的人声。
- `asmr_as_code/assets/ir/`：TH Köln 的 KU100 近场 HRIR 和 HUTUBS 耳廓数据，CC BY 4.0。

## 现状

项目有 98 项自动测试，覆盖离线渲染、实时推流、排队和插入、换工具和换边、双轨、HRIR 与 PEQ。CI 在 Python 3.9 和 3.12 上运行。3.12 还会设置 `ASMR_REAL_ASSETS=1`，执行其中两项使用真实素材的完整演示检查。项目也曾用 Kokoro（英文和中文）与 Fish Audio 在推流时现场合成人声。

还没验证的：长时间运行。

以后可能做：演示页的混音板和连本机服务的实时模式、浏览器里的 Kokoro、KU100 数据集自带的耳机补偿选项。

## AI 致谢

这个项目离不开 AI 的帮助：在人的方向和审核下，由 Claude 和 ChatGPT（Codex）协助开发。演示人声由 Kokoro-82M 生成。
