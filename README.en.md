# asmr-as-code

[中文](README.md)

**ASMR as code**: orchestrate ASMR in JSON, mix it live, stream it over HLS, and steer it in real time over HTTP, by hand or by an AI.

Sound segments, tool changes, side changes, voice lines, interjections and a single breath all go into one script that renders offline or streams live. The voice sits at your ear: it is convolved with near-field HRIRs of a KU100 dummy head; single-ear material has a cap on the far ear, so it stays on its side; and the whole mix can run through a PEQ to compensate your headphones.

Who it is for:
- developers of interactive ASMR or AI-driven streams: an AI reads `/state` and sends `POST /cmd` to change tools, switch sides or slip in a line while it chats;
- people raising their own AI characters, whether an account an AI runs by itself (like the DeepSeek-powered “大肥鱼” characters on Chinese video sites), an AI companion or an agent: give it a voice at the listener's ear and a sound desk it can work itself ([skills/asmr](skills/asmr/SKILL.md));
- AI and LLM streamers: let an LLM run an ASMR livestream, reading the chat and changing tools, switching sides, slipping in lines and chatting on its own, streamed as standard HLS;
- people working on binaural and spatial audio: the engine, HRIRs and PEQ are plain Python;
- ASMR makers: lay out a session in one JSON file and render the finished audio offline.

## Demo

Listen with headphones: [Chinese demo](docs/media/demo.zh.m4a) (Kokoro's `zf_xiaobei`, with a strong northeastern Chinese accent) and [English demo](docs/media/demo.en.m4a), 90 seconds each.

**Demo page**: [skywingjam.github.io/asmr-as-code/demo](https://skywingjam.github.io/asmr-as-code/demo/) has a ragdoll cat. Rub its ears with the tools, or pick a line and let it happen by itself, with the matching command shown under the cat. Further down, play the full 90-second demo and see which ear each sound is on. It comes in Chinese and English. In a local clone, open `docs/demo/index.html` straight in a browser (the data for the 90 seconds comes from `python -m tools.build_demo_page`).

**Video**: [on Bilibili, BV1drCEzuE6L](https://www.bilibili.com/video/BV1drCEzuE6L/) (Chinese, about 2:45): the scene file, lines cut in, an AI agent at the controls, and why it sounds close to your ear. The character art and the narrator's voice in it are not part of this repository; credits are in the video description.

They come from two scenes in `examples/`, using the assets in this repo (sound clips from MTO KN and voice lines made with Kokoro-82M). To render one yourself:

```sh
python -m asmr_as_code.simulate examples/scene.en.json examples/out/demo.en.wav --timeline examples/out/timeline.en.json
```

What happens in it:

| Time | Action |
|---|---|
| 0:00 | Opening line; cotton swab on the left ear |
| 0:18 | An **inserted** line: spoken as soon as it is ready, the swab keeps going |
| 0:34 | A **queued** switch to the right ear and a small brush, with a line once it has switched |
| 0:54 | Stop, a line, then one breath at the right ear |
| 1:05 | Ear massage on both ears, then the close |

`--timeline` also writes when each action, line and insert starts and ends and on which ear ([docs/timeline-format.md](docs/timeline-format.md), in Chinese), ready for a visualisation.

## Quick start

You need Python 3.9+, numpy, scipy and the ffmpeg program.

```sh
git clone https://github.com/SkywingJam/asmr-as-code.git
cd asmr-as-code
python -m pip install -e .            # or just numpy and scipy
python -m unittest discover           # tests use synthetic sounds only, no audio device
```

**Render a scene offline:**

```sh
python -m asmr_as_code.simulate examples/scene.en.json examples/out/demo.en.wav
```

**Live streaming** prepares the opening and upcoming tools in the background, including two-lane switches and changes with a spoken line. Run this optional command once per machine and again after replacing audio. Without an index, playback may have to wait for the next stroke boundary.

```sh
python -m asmr_as_code.index_beds examples/catalog.mtokn.json
```

Start the server, send commands from another terminal and open the returned link in a browser. See [configuration](docs/configuration.md#实时切换与响度索引) for settings and fallback options.

```sh
python -m asmr_as_code.server --catalog examples/catalog.mtokn.json --port 8000

curl -X POST localhost:8000/cmd -d '{"op":"open","tool":"swab","side":"L","say":{"clip":"../assets/voice/en-af_nicole/01.wav"}}'
curl -X POST localhost:8000/cmd -d '{"op":"say","mode":"insert","clip":"../assets/voice/en-af_nicole/03.wav"}'
curl -X POST localhost:8000/cmd -d '{"op":"side","side":"R"}'
curl -X POST localhost:8000/cmd -d '{"op":"end"}'
```

The server listens on `127.0.0.1` by default. `POST /cmd` has no authentication; it is meant for a trusted local caller.

## Concepts

- **Catalog** ([docs/catalog-format.md](docs/catalog-format.md)): which segments each tool has, on which ear, and how their loudness lines up. When a segment is about to end, the engine moves on to another one of the same tool on the same side. One-off sounds, such as a breath, are listed separately.
- **Scenes and commands** ([docs/scenes-and-api.md](docs/scenes-and-api.md)): offline, a list of timed events; live, the same commands over HTTP: `open`, `bed`, `side`, `say`, `stop`, `resume`, `seq`, `end` and more.
- **Queue or insert**: `say` waits by default until the actions before it are done; `mode: "insert"` speaks as soon as the line is ready, without disturbing what is queued. A tool or side change waits for the current stroke to finish, fades out, optionally says a line, and starts the new segment at the start of a stroke.
- **Where the voice is**: voice lines are convolved with KU100 near-field HRIRs, so they sound right at your ear; `side: "C"` puts a line straight in front (for narration). The bed ducks while a line is spoken, and the line lands in the quietest moment ahead. `then` can follow a line with a breath.
- **Two voices**: a session can have a second voice, one on each ear, taking turns.
- **Swappable TTS**: the interface is `tts(text, voice) -> wav_path`. Included: a silent fake (for tests), Fish Audio (key read only from the `FISH_API_KEY` environment variable) and Kokoro (optional). Or use pre-made audio for every line (`clip`).
- **Streaming**: the mix runs 0.5 s ahead of the wall clock in 0.1 s blocks; ffmpeg encodes it to AAC in 1 s HLS segments, played by the browser's native `<audio>`. `/state` shows what is going on, `/events` gives the event log.

Settings: [docs/configuration.md](docs/configuration.md). The docs are in Chinese for now.

## For AI agents

`skills/asmr/` is a skill in the Agent Skills format: `SKILL.md` tells an agent how to run an ASMR session (pick sounds, open, speak in, chat, follow reminders, close), and `asmr.py` is the command-line script it uses, standard library only. The skill text is in Chinese; the commands and the HTTP API it drives are the same in any language.

- Claude Code: copy the whole folder to `.claude/skills/asmr/` in your project (or `~/.claude/skills/asmr/` for yourself).
- Other tools that read Agent Skills (Codex, for example): put it in the folder that tool loads skills from.
- Set `ASMR_URL` to the stream service, default `http://127.0.0.1:8000`. When another agent is the second voice of a duo session, give it `ASMR_WHO=partner` (the second voice id in the service config).

The script works from a terminal too: `python3 skills/asmr/asmr.py --help`.

## Why a PEQ

Binaural rendering relies on fine high-frequency detail for direction and distance, and a headphone's own response adds its own peaks and dips right there. Engel et al. (2019) compared individual headphone compensation, generic compensation and none: generic compensation reduced coloration, raised overall quality and improved distance perception compared with none, and for non-individual renderings (like this project's KU100 renders) it gave benefits similar to individual compensation.

So the engine can run the whole mix through a PEQ (a subset of the Equalizer APO format, [docs/peq-format.md](docs/peq-format.md)); a published measurement profile for your headphones will do. `examples/peq.txt` only shows the format and is not tuned for any headphone.

- I. Engel, D. L. Alon, P. W. Robinson, R. Mehra, "The effect of generic headphone compensation on binaural renderings," AES International Conference on Immersive and Interactive Audio, York, 2019.

## Tools for preparing sounds

`tools/` has scripts for working with this kind of material: which ear is playing (`sides`), grouping one-off sounds (`shot_groups`), finding breaths (`breathscan`), checking whether a voice is whispered (`voicecheck`), measuring energy in the bands a PEQ cuts (`harsh`), synthesising keyboard and drawer sounds (`kbd_synth`, `thud_synth`), and stream load measurement (`stream_load`). See [docs/tools.md](docs/tools.md).

## Assets and licence

The code is under the [MIT License](LICENSE). **The MIT License does not cover the asset files**; see [ASSETS.md](ASSETS.md) for the source and licence of each:

- `assets/mtokn/`: sound clips from the YouTube channel [MTO KN](https://www.youtube.com/@jojokeiosu). The channel description says: "音声の使用につきましては基本的にフリーですのでご自由に使っていただいてかまいません。" ("The sounds are basically free to use; feel free to use them.") Use them as the creator describes; for commercial use or to redistribute the clips on their own, please contact the creator first. The clips are only played back by the program and have not been used to train any generative model; if the creator would rather they were not here, an issue is enough and we will remove them (see [ASSETS.md](ASSETS.md)).
- `assets/voice/`: voice lines made with Kokoro-82M (Apache-2.0).
- `asmr_as_code/assets/ir/`: KU100 near-field HRIRs from TH Köln and HUTUBS pinna data, CC BY 4.0.

## Status

The 98 automated tests cover offline rendering, live streaming, queueing and inserts, tool and side changes, paired lanes, HRIRs and PEQ. CI runs on Python 3.9 and 3.12. The 3.12 job also sets `ASMR_REAL_ASSETS=1` to include the two checks that render full demos from real assets. Earlier live sessions used Kokoro (English and Chinese) and Fish Audio for speech synthesis.

Not yet verified: long runs.

Maybe later: a mixing desk and a live mode against a local server on the demo page, Kokoro in the browser, and the headphone compensation filters that ship with the KU100 dataset as an option.

## AI Acknowledgements

This project would not have been possible without the help of AI. It was developed with assistance from Claude and ChatGPT (Codex), with human direction and review. The demo voices were generated with Kokoro-82M.
