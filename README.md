# asmr-as-code

[English](README.en.md)

**ASMR as code**：用 JSON 编排 ASMR，实时混音，用 HLS 推流，由人或 AI 通过 HTTP 命令实时控制。

音效段落、换工具、换边、人声、插话、一口吐气，全写成一份可以离线渲染、也可以实时推流的编排。人声落在耳边：用 KU100 人工头的近场 HRIR 做卷积；单耳素材的远耳有上限，听起来贴在一侧；整段混音可以过 PEQ 补偿耳机频响。

适合：
- 做互动 ASMR、AI 驱动推流的开发者：AI 读 `/state`，发 `POST /cmd`，就能边聊边换工具、换边、插一句话；
- 研究双耳和空间音频的人：引擎、HRIR、PEQ 都是能读的 Python；
- 做 ASMR 内容的人：用一份 JSON 排好一场，离线渲染出成品。

## 演示

戴耳机听：[中文演示](docs/media/demo.zh.m4a)（人声是 Kokoro 的 `zf_xiaobei`，一口东北味）、[英文演示](docs/media/demo.en.m4a)，各 90 秒。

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

**实时推流**：起服务，发命令，用浏览器打开返回的链接听。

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
- **人声的位置**：人声用 KU100 近场 HRIR 卷积，听起来在耳边；说话时背景压低，落在接下来最安静的地方。`then` 可以在话后接一口吐气。
- **两个声音**：一场里可以有第二个声音，各占一只耳朵，轮流说话。
- **TTS 可以换**：接口是 `tts(text, voice) -> wav_path`。自带不出声的假实现（测试用）、Fish Audio（key 只从环境变量 `FISH_API_KEY` 读）和 Kokoro（可选依赖）。也可以全部用预先生成的音频（`clip`）。
- **推流**：混音领先墙钟 0.5 秒，每 0.1 秒一块，ffmpeg 编成 AAC、1 秒一段的 HLS，浏览器用原生 `<audio>` 播放。`/state` 看现场，`/events` 拉事件。

配置项见 [docs/configuration.md](docs/configuration.md)。

## 为什么要 PEQ

双耳渲染靠耳朵对高频细节的判断来定方位和远近，耳机自己的频响会在这一段叠上起伏。Engel 等人（2019）比较了按个人测的耳机补偿、通用的耳机补偿和不补偿：通用补偿比不补偿染色更少、整体质量更高、远近感更好；对不是按个人做的渲染（比如本项目用 KU100 人工头），通用补偿的效果和按个人测的接近。

所以引擎可以整段过一份 PEQ（Equalizer APO 格式的子集，见 [docs/peq-format.md](docs/peq-format.md)），用你耳机的公开测量配置就行。仓库里的 `examples/peq.txt` 只是格式示例，没有针对任何耳机。

- I. Engel, D. L. Alon, P. W. Robinson, R. Mehra, “The effect of generic headphone compensation on binaural renderings,” AES International Conference on Immersive and Interactive Audio, York, 2019.

## 素材处理脚本

`tools/` 里是做这类素材用得上的脚本：判断哪只耳朵在响（`sides`）、单次音效分组（`shot_groups`）、找吐气（`breathscan`）、测人声是不是耳语（`voicecheck`）、测 PEQ 削减频带的能量（`harsh`）、合成键盘和抽屉声（`kbd_synth`、`thud_synth`）、推流负载测量（`stream_load`）等。用法见 [docs/tools.md](docs/tools.md)。

## 素材与许可

代码用 [MIT License](LICENSE)。**MIT 不覆盖素材文件**，每份素材的来源和许可见 [ASSETS.md](ASSETS.md)：

- `assets/mtokn/`：YouTube 频道 [MTO KN](https://www.youtube.com/@jojokeiosu) 的音效片段。频道简介写着“音声の使用につきましては基本的にフリーですのでご自由に使っていただいてかまいません。” 按原作者的说明使用；商用或单独转发这些素材，请先联系原作者。
- `assets/voice/`：Kokoro-82M（Apache-2.0）生成的人声。
- `asmr_as_code/assets/ir/`：TH Köln 的 KU100 近场 HRIR 和 HUTUBS 耳廓数据，CC BY 4.0。

## 现状

能跑通的：离线渲染、实时推流、排队和插入、换工具和换边、两个声音、HRIR、PEQ，38 项自动测试（一项需要真实素材，缺了就跳过）。测试在 Python 3.9 和 3.15 上都跑过。实时推流时用 Kokoro 现场合成人声（英文和中文）也试过。

还没验证的：真实调用 Fish（需要你自己的 key 和声音 ID）、长时间运行。

以后可能做：演示页（混音板 + 时间线）、浏览器里的 Kokoro、KU100 数据集自带的耳机补偿选项。
