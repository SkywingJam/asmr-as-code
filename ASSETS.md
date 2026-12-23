# 素材与许可

代码使用根目录的 MIT License。下列测量数据使用各自的 CC BY 4.0 许可。

| 文件 | 来源与作者 | 许可 | 本仓库中的处理 |
|---|---|---|---|
| `asmr_as_code/assets/ir/ku100-near-L.npy`、`ku100-near-R.npy` | TH Köln，Arend、Neidhardt、Pörschmann，Spherical Near-Field HRIR Compilation of the Neumann KU100，[Zenodo 4297951](https://zenodo.org/records/4297951) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 从近场测量数据渲染固定位置的左右耳脉冲响应，峰值归一化；参数见同目录 `README.json` |
| `asmr_as_code/assets/ir/ku100-D-near-L.npy`、`ku100-D-near-R.npy` | 上述 KU100 数据，加上 Brinkmann 等人的 HUTUBS 耳廓数据，[doi:10.14279/depositonce-8487](https://doi.org/10.14279/depositonce-8487) | 两组原始数据均为 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 使用 HUTUBS 的耳廓 D，即处理工具中的 pp46，渲染近耳响应 |
| `asmr_as_code/assets/ir/ku100-D-arc.npz` | 同上两组数据及作者 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 渲染脸前轨迹的响应表，左右耳间每 2 度一个位置；包含派生加工，格式和轨迹见 `README.json` |
| `examples/out/` 中由脚本生成的键盘、抽屉、椅子、吐息候选，以及测试生成的噪声、正弦和静音 | SkywingJam，`tools/kbd_synth.py`、`tools/thud_synth.py`、`tools/make_demo.py` 和测试代码 | 与代码相同的 MIT License | 全部为数学合成，无真人录音；输出目录不纳入版本控制 |

IR 的生成工具是 [auto-asmr](https://github.com/nasuiyile/auto-asmr)，其代码使用 GPL-3.0。
本仓库收录上述渲染数据，不收录或运行该工具的源码。
保留这些数据时请一并保留作者、数据集链接、许可链接和派生处理说明。

## 真实演示音效

MIT 不覆盖 MTO KN 音效；演示混音也保留这些素材的使用条件。

### MTO KN 的 ASMR 音效片段

`assets/mtokn/` 里的片段都切自 YouTube 频道 **MTO KN** 的视频，用来演示引擎怎么编排这些音效。

- 频道：MTO KN，https://www.youtube.com/@jojokeiosu
- 频道简介原话：“音声の使用につきましては基本的にフリーですのでご自由に使っていただいてかまいません。”
- 查看日期：2026-12-10

**许可**：本仓库的 MIT license 不覆盖这些素材；按原作者的说明使用；商用或单独转发素材请先联系原作者。

**怎么用的**：程序把这些片段原样播放。引擎只决定哪一段在什么时候、从哪只耳朵放出来，做的处理只有音量、淡入淡出、远耳上限和耳机补偿这类播放时的调整。这些片段没有被用来训练任何生成式模型（包括语音和音效模型）。这个项目里的“AI”，指的是 AI agent 可以发命令来控制播放；这只是使用程序的一种方式，和人直接发命令、写编排是一样的。演示里说话的声音是另外用 Kokoro-82M 合成的，和这些片段无关。

**致原作者**：如果您不希望这些片段出现在这里，请在本仓库开一个 issue，我们会尽快移除。

> **使い方について**：これらの音声は、プログラムがそのまま再生しています。エンジンが決めるのは、どの区間をいつ、どちらの耳で流すかだけで、加える処理は音量、フェード、反対側の耳の音量の上限、ヘッドホン補正といった再生時の調整に限られます。生成AIモデル（音声や効果音のモデルを含む）の学習には一切使用していません。このプロジェクトの「AI」とは、AIエージェントがコマンドを送って再生を操作できるという意味で、人が直接コマンドを送ったり台本を書いたりするのと同じく、使い方の一つにすぎません。デモで話している声は Kokoro-82M で別に合成したもので、これらの音声とは関係ありません。
>
> **制作者の方へ**：ここに掲載されることを望まれない場合は、このリポジトリで issue を開いてお知らせください。速やかに削除いたします。

> **How they are used**: the program plays these clips back as they are. The engine only decides which part plays when and in which ear; the only processing is playback adjustment such as volume, fades, the far-ear cap and headphone compensation. They have not been used to train any generative model, including voice or sound models. "AI" in this project means that an AI agent can send the commands that control playback — one way to use the program, like a person sending commands or writing a scene. The voice in the demos is synthesised separately with Kokoro-82M and has nothing to do with these clips.
>
> **To the creator**: if you would rather these clips were not here, please open an issue in this repository and we will remove them promptly.

格式：48 kHz 立体声 Opus，160 kbps，从原视频音轨直接切出，没有做响度或其他处理（响度对齐由引擎做）。每个片段的工具、耳朵、原片起止秒数和声音备注见同目录的 `manifest.json`。

| 文件 | 工具 | 耳朵 | 视频标题 | 链接 | 原片起止 |
|---|---|---|---|---|---|
| `mtokn-swab-R.opus` | 棉签（`swab`） | 右 | 【イヤホン推奨】耳かき音(綿棒1.1)【ear cleaning ASMR】 | https://www.youtube.com/watch?v=1X7n6YVW08c | 0:00.15–0:22.85 |
| `mtokn-swab-L.opus` | 棉签（`swab`） | 左 | 【イヤホン推奨】耳かき音(綿棒1.1)【ear cleaning ASMR】 | https://www.youtube.com/watch?v=1X7n6YVW08c | 5:18.25–5:41.65 |
| `mtokn-spatula-swab-R.opus` | 扁头棉签（`spatula_swab`） | 右 | 【イヤホン推奨】(綿棒)耳かき音(ヘラ型)【ear cleaning ASMR】 | https://www.youtube.com/watch?v=UyoL-FDzcLE | 0:00.35–0:27.15 |
| `mtokn-spatula-swab-L.opus` | 扁头棉签（`spatula_swab`） | 左 | 【イヤホン推奨】(綿棒)耳かき音(ヘラ型)【ear cleaning ASMR】 | https://www.youtube.com/watch?v=UyoL-FDzcLE | 7:01.25–7:26.40 |
| `mtokn-brush-R.opus` | 小毛刷（`brush`） | 右 | 【イヤホン推奨】耳かき音(筆と若干綿棒)【ear cleaning ASMR】 | https://www.youtube.com/watch?v=TlAvCd9UEyA | 0:00.20–0:23.25 |
| `mtokn-brush-L.opus` | 小毛刷（`brush`） | 左 | 【イヤホン推奨】耳かき音(筆と若干綿棒)【ear cleaning ASMR】 | https://www.youtube.com/watch?v=TlAvCd9UEyA | 4:18.00–4:40.65 |
| `mtokn-metal-pick-R.opus` | 金属耳挖（`metal_pick`） | 右 | 【イヤホン推奨】金属製耳かきでガリガリ耳掃除【片耳ずつ】 | https://www.youtube.com/watch?v=AUDvCoIDGV8 | 0:00.40–0:26.50 |
| `mtokn-bonten-R.opus` | 梵天（`bonten`） | 右 | 【イヤホン推奨】金属製耳かきでガリガリ耳掃除【片耳ずつ】 | https://www.youtube.com/watch?v=AUDvCoIDGV8 | 9:31.15–9:59.00 |
| `mtokn-blow-R.opus` | 吹气（`blow`） | 右 | 【イヤホン推奨】金属製耳かきでガリガリ耳掃除【片耳ずつ】 | https://www.youtube.com/watch?v=AUDvCoIDGV8 | 11:15.45–11:30.85 |
| `mtokn-metal-pick-L.opus` | 金属耳挖（`metal_pick`） | 左 | 【イヤホン推奨】金属製耳かきでガリガリ耳掃除【片耳ずつ】 | https://www.youtube.com/watch?v=AUDvCoIDGV8 | 11:31.20–11:58.80 |
| `mtokn-bonten-L.opus` | 梵天（`bonten`） | 左 | 【イヤホン推奨】金属製耳かきでガリガリ耳掃除【片耳ずつ】 | https://www.youtube.com/watch?v=AUDvCoIDGV8 | 21:10.65–21:33.00 |
| `mtokn-blow-L.opus` | 吹气（`blow`） | 左 | 【イヤホン推奨】金属製耳かきでガリガリ耳掃除【片耳ずつ】 | https://www.youtube.com/watch?v=AUDvCoIDGV8 | 22:55.15–22:57.85 |
| `mtokn-finger-massage-both.opus` | 手指按摩（`finger_massage`） | 双耳 | 【イヤホン推奨】指で耳のマッサージ音(ゆっくり)【ear massage asmr】 | https://www.youtube.com/watch?v=fMGeW7hi6R0 | 0:00.15–0:26.55 |
| `mtokn-swab-poke-both.opus` | 棉签束戳耳洞（`swab_poke`） | 双耳 | 【イヤホン推奨】穴を突いてる音【バイノーラル録音】 | https://www.youtube.com/watch?v=19JClWwcJxs | 0:01.15–0:28.50 |
| `mtokn-binaural-pick-both.opus` | 压迫感耳挖（`binaural_pick`） | 双耳 | 【イヤホン推奨】バイノーラル耳かき | https://www.youtube.com/watch?v=Wpf-wbcDy6c | 0:01.65–0:24.80 |
| `mtokn-razor-both.opus` | 剃刀（`razor`） | 双耳 | 【イヤホン推奨】カミソリの耳剃り・首剃り音【Shaving Sounds】 | https://www.youtube.com/watch?v=jGVTgea3RB8 | 0:02.10–0:29.05 |
| `mtokn-breath-L-1.opus` | 吐息（`breath`） | 左 | 【イヤホン推奨】バイノーラル吐息のみ【両耳交互】 | https://www.youtube.com/watch?v=1cY3u1vCO4g | 1:06.15–1:09.60 |
| `mtokn-breath-R-1.opus` | 吐息（`breath`） | 右 | 【イヤホン推奨】バイノーラル吐息のみ【両耳交互】 | https://www.youtube.com/watch?v=1cY3u1vCO4g | 1:09.80–1:13.30 |
| `mtokn-breath-R-2.opus` | 吐息（`breath`） | 右 | 【イヤホン推奨】バイノーラル吐息のみ【両耳交互】 | https://www.youtube.com/watch?v=1cY3u1vCO4g | 3:21.95–3:25.75 |
| `mtokn-breath-L-2.opus` | 吐息（`breath`） | 左 | 【イヤホン推奨】バイノーラル吐息のみ【両耳交互】 | https://www.youtube.com/watch?v=1cY3u1vCO4g | 9:50.15–9:52.55 |

## 预生成人声

以下是随素材提供的许可核对记录，保留原文、链接与查看日期。模型许可与输出音频的说明均来自该记录；本次只复制 WAV，未再分发权重、声音包或生成环境。

## 演示人声的许可说明

本目录的 wav 由 Kokoro-82M v1.0 在本机生成（2026-12-10），参数和版本见 `manifest.json`。资料核对于 2026-12-10。以下是对公开文字的阅读，不是法律意见。

### 结论

- 模型权重和声音包（`voices/*.pt`）：Apache-2.0。
- 生成的音频：模型页和仓库都没有对输出加任何限制，可以放进公开仓库。Apache-2.0 的署名和 NOTICE 义务针对的是再分发“作品”（代码、权重），不针对模型生成的音频，所以署名不是硬性要求；建议在 README 里写一句来源（下面有现成的句子）。
- CC BY 训练数据：模型页列出的 CC BY 数据只有两份，分别只用在几个特定声音上（日文 Koniwa 的 3 个故事声音和 1 个男声、法语 ff_siwis）。本目录用到的 3 个声音（`zf_xiaobei`、`af_nicole`、`jf_alpha`）在 VOICES.md 里都没有 CC BY 标注，所以不涉及。
- 如果以后要用带 CC BY 标注的声音（如 `jf_gongitsune`、`jf_nezumi`、`jf_tebukuro`、`jm_kumo`、`ff_siwis`）：CC BY 是否延伸到“用这些数据训练出的模型所生成的音频”，目前没有定论。稳妥做法是按 CC BY 给原数据署名（作品名、作者、许可链接）。

### 原文与链接

#### 模型页 https://huggingface.co/hexgrad/Kokoro-82M （修订 `f3ff3571791e39611d31c381e3a41a3af07b4987`）

- 元数据：`license: apache-2.0`
- > With Apache-licensed weights, Kokoro can be deployed anywhere from production environments to personal projects.
- > This is an Apache-licensed model, and Kokoro has been deployed in numerous projects and commercial APIs. We welcome the deployment of the model in real use cases.
- 训练数据：
  > Kokoro was trained exclusively on **permissive/non-copyrighted audio data** and IPA phoneme labels. Examples of permissive/non-copyrighted audio include:
  > - Public domain audio
  > - Audio licensed under Apache, MIT, etc
  > - Synthetic audio generated by closed TTS models from large providers
- CC BY 一节：
  > The following CC BY audio was part of the dataset used to train Kokoro v1.0.
  >
  > | Audio Data | Duration Used | License |
  > | --- | --- | --- |
  > | Koniwa `tnc` | <1h | CC BY 3.0 |
  > | SIWIS | <11h | CC BY 4.0 |

#### 声音列表 https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md

日文表有 CC BY 一列：

> | jf_alpha | 🚺 | B | H hours | C+ | `1bf4c9dc` | |
> | jf_gongitsune | 🚺 | B | MM minutes | C | `1b171917` | gongitsune |
> | jf_nezumi | 🚺 | B | _M minutes_ 🤏 | C- | `d83f007a` | nezuminoyomeiri |
> | jf_tebukuro | 🚺 | B | MM minutes | C | `0d691790` | tebukurowokaini |
> | jm_kumo | 🚹 | B | _M minutes_ 🤏 | C- | `98340afd` | kumonoito |

法语表：`ff_siwis` 标注 SIWIS。美式英语和中文的表没有 CC BY 列。

#### 代码仓库 https://github.com/hexgrad/kokoro

- `LICENSE`：Apache License, Version 2.0（GitHub 识别为 `Apache-2.0`）。
- 音素化库 misaki（https://github.com/hexgrad/misaki）：Apache-2.0。

#### 本机安装的其他依赖（只在生成时用，不进仓库）

- `pyopenjtalk` 0.4.1：MIT；`fugashi` 1.5.2：MIT AND BSD-3-Clause；`jieba` 0.42.1：MIT；`unidic-lite` 1.0.8：包元数据没写许可（上游 UniDic 为 BSD/LGPL/GPL 三选一）。这些只影响生成环境，不影响生成出的音频。

### 建议的署名句

> Demo voice lines were synthesized with [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) (Apache-2.0) by hexgrad, voices `zf_xiaobei`, `af_nicole`, `jf_alpha`.

### 拿不准的地方

- 训练数据里有“大厂闭源 TTS 生成的合成音频”。部分服务商的条款限制用其输出训练模型，这是训练者和服务商之间的事，模型页按美国版权局的指引认为合成音频不受版权保护；对我们使用输出没有已知影响，但没有判例。
- 生成音频本身能否享有版权、归谁，各地法律不同；放进 MIT 仓库时，按仓库许可一起发布即可，不需要额外声明。

### 附：kokoro-js（npm）在浏览器里能不能念中文和日文

依据：阅读 `kokoro-js` 1.2.1（npm 最新版，2026-12-10 查询）的 README 和 GitHub 上 `kokoro.js/src` 的源码。**没有实际运行。**

- 不能直接念。`generate(text, { voice })` 只接受 VOICES 表里的声音，表里只有 `af_*`、`am_*`、`bf_*`、`bm_*`；日文和中文声音在源码里是注释掉的：`// TODO: Add support for other languages:`（后面是 `jf_alpha` 等）。
- 音素化只有英文：`phonemize.js` 用 npm 的 `phonemizer`（espeak-ng 的 WASM 版），语言写死为 `language === "a" ? "en-us" : "en"`。
- 可以绕过：`generate_from_ids(input_ids, { voice, speed })` 不检查声音表，按名字从 `onnx-community/Kokoro-82M-v1.0-ONNX` 下载 `voices/<名字>.bin`，而这个 ONNX 仓库确实有 `zf_xiaobei.bin`、`jf_alpha.bin` 等全部中日文声音（已查文件列表）。所以可以在别处（比如构建时用 Python 的 misaki）先把中日文转成音素，在浏览器里用 `tts.tokenizer(phonemes)` 得到 id，再调 `generate_from_ids`。这条路是读源码推出来的，没跑过；中文的声调符号（→↗↓↘）在 ONNX 版的 tokenizer 里能否正确映射，需要实测。
- 结论：演示要中日文的话，用预先生成的 wav（本目录）最稳；浏览器实时合成目前只适合英文。

### 人声文件索引

24 kHz、单声道、PCM 16-bit WAV；未后处理。每份声线目录带局部 manifest，根 manifest 保留完整生成参数、模型修订号与 SHA-256。日文目前只有 01，一并提供但不用于中英文演示。

中文台词是东北口音的说法。misaki 把“动弹”“刺挠”“利索”念成了重读，没有轻声，Kokoro v1.0 的中文音素化会原样保留非汉字，所以这几处在 manifest 的 `input` 里直接写了轻声的音素；台词里不写“儿”，这个声音自己会带儿化；`text` 是台词原文。英文 01 的 Shh 用的是 `[词](/音素/)` 写法。

| 文件 | 语言 | 声线 | 台词 | 秒数 |
|---|---|---|---|---|
| `assets/voice/zh-zf_xiaobei/01.wav` | zh | `zf_xiaobei` | 来，别动弹啊，我这就开整了。 | 4.075 |
| `assets/voice/zh-zf_xiaobei/02.wav` | zh | `zf_xiaobei` | 先整左边，轻点的。 | 3.450 |
| `assets/voice/zh-zf_xiaobei/03.wav` | zh | `zf_xiaobei` | 刺挠不？刺挠你就吱一声。 | 3.900 |
| `assets/voice/zh-zf_xiaobei/04.wav` | zh | `zf_xiaobei` | 左边整完了，换右边啊。 | 3.850 |
| `assets/voice/zh-zf_xiaobei/05.wav` | zh | `zf_xiaobei` | 最后再给你吹吹。 | 3.425 |
| `assets/voice/zh-zf_xiaobei/06.wav` | zh | `zf_xiaobei` | 行了，整利索了，赶紧睡吧。 | 3.950 |
| `assets/voice/en-af_nicole/01.wav` | en | `af_nicole` | Shh, stay still. I'm about to start. | 4.275 |
| `assets/voice/en-af_nicole/02.wav` | en | `af_nicole` | Let's begin on the left, nice and gentle. | 4.950 |
| `assets/voice/en-af_nicole/03.wav` | en | `af_nicole` | Tell me if it tickles. | 2.525 |
| `assets/voice/en-af_nicole/04.wav` | en | `af_nicole` | Switching to the right now. | 2.700 |
| `assets/voice/en-af_nicole/05.wav` | en | `af_nicole` | One last little breath. | 2.800 |
| `assets/voice/en-af_nicole/06.wav` | en | `af_nicole` | All done. Good night. | 2.600 |
| `assets/voice/ja-jf_alpha/01.wav` | ja | `jf_alpha` | お疲れさま、ゆっくり休んでね。 | 3.100 |

## 演示音频

`docs/media/demo.zh.m4a`、`docs/media/demo.en.m4a` 由 `examples/scene.zh.json`、`examples/scene.en.json` 渲染，混合了上面的 MTO KN 片段和 Kokoro 人声；里面的素材按各自的来源和许可，MIT 不覆盖。

## 演示页

`docs/demo/` 里的声音都有出处，MIT 不覆盖它们；页面的图画和代码随项目使用 MIT License。

| 文件 | 来源 | 许可 | 处理 |
|---|---|---|---|
| `docs/demo/audio/bed-*.js`、`breath-*.js` | 上面的 MTO KN 片段 | 同上：按原作者说明使用，商用或单独转发请先联系原作者 | 剪首尾，循环接缝交叉淡化，转 MP3。用手蹭的时候，页面会按手的快慢和位置调音量、音色，播放速度随机浮动 4% 以内；左耳吹气用的是右耳那条，左右声道对调 |
| `docs/demo/audio/v-*.js` | Kokoro-82M v1.0，声音 `zf_xiaobei`、`af_nicole`，2026-12-23 在本机离线合成 | Apache-2.0，见上文 | 剪首尾静音，转 MP3，播放时用下一行的响应摆位置 |
| `docs/demo/hrir.js` | 上面的 `ku100-D-arc.npz` | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 每 6 度取一个位置，截到 1024 点，对齐各角度响度，转 16 位 |
| `docs/demo/audio/purr.js` | 真猫的呼噜声，[TRP 录制，Freesound 717866](https://freesound.org/s/717866/) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) | 取公开试听档，低切，剪成循环，压平几处特别响的呼吸，转 MP3 |
| `docs/demo/fonts.css` | [寒蝉圆体 ChillRound](https://github.com/Warren2060/ChillRound) | SIL OFL 1.1，全文见 `docs/demo/OFL-ChillRound.txt` | 只留页面用到的字，改了内部字体名 |
