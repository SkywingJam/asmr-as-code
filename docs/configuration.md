# 配置与运行

Python 要求 3.9 或更新版本，运行依赖为 numpy、scipy 和外部程序 ffmpeg。
scipy 用于 HRIR 卷积、滤波、PEQ、包络和远耳处理；没有额外的 Python 响度库。
响度测量调用 ffmpeg 的 EBU R128 `loudnorm`。服务编码为 AAC 192k，HLS 每段约 1 秒。

从仓库根目录运行：

```sh
python -m tools.make_demo
python -m asmr_as_code.simulate examples/scene.json examples/out/demo.wav
python -m asmr_as_code.server --config examples/config.json
```

`--config` 读取 JSON，包含 `server`、`engine`、`timing` 三节。
配置文件中的路径相对于配置文件；命令行指定的路径相对于当前目录。
命令行覆盖 `server` 中的同名项。未知配置键会报错。
引擎配置按进程生效，应在创建引擎和工作线程之前加载；同一进程使用同一套混音参数。

## 服务配置

| JSON 键与同名命令行选项 | 默认值 | 用途 |
|---|---|---|
| `bind` / `--bind` | `127.0.0.1` | 监听地址 |
| `port` / `--port` | `8000` | HTTP 端口 |
| `catalog` / `--catalog` | `examples/catalog.json` | 素材清单 |
| `state_dir` / `--state-dir` | `.state` | TTS 缓存、用量和事件记录的根目录 |
| `hls` / `--hls` | 状态目录下的 `hls/` | 专用可清空的切片目录。启动和停止时会清空 |
| `public_url` / `--public-url` | `http://127.0.0.1:<port>/` | `open` 返回的播放页链接 |
| `tts` / `--tts` | `fake` | `fake`、`fish` 或 `kokoro`；`--fake-tts` 是假实现的简写 |
| `daily_chars` / `--daily-chars` | `6000` | Fish 每个本地日最多生成的字符数，含风格和语音标签；命中缓存不计费 |
| `idle` / `--idle` | `180` 秒 | 播放中超过此时间未拉流则关闭 |
| `ready_timeout` / `--ready-timeout` | `600` 秒 | 开场后一直无人开始听的等待上限 |
| `max_session_min` / `--max-session-min` | `120` 分钟 | 一场最长时间 |
| `action_reminder_median` / `--action-reminder-median` | `4` 分钟 | 同一个动作持续多久后提醒控制方（发命令的人或 AI）换点什么，取随机等待时间的中位数；提醒以 `action_reminder` 事件出现在 `/events` 和 `notify_url` |
| `action_reminder_again_median` / `--action-reminder-again-median` | `3` 分钟 | 提醒之后动作仍未变化时，下一次提醒控制方的中位等待时间 |
| `partner_voice` / `--partner-voice` | `partner` | 双轨会话第二个声线 ID |
| `notify_url` / `--notify-url` | `null` | 可选的事件 JSON HTTP 回调地址 |
| `voices`，仅 JSON | `{"main":{},"partner":{}}` | 声线 ID 到提供商配置的映射；可自行改 ID |

服务面向可信的本地调用方，`POST /cmd` 可修改当前会话，不含身份认证。
`state_dir` 下的文本日志包含命令和合成文本，输出目录均应由运行者自行管理。
每个服务进程使用自己的状态目录和 HLS 目录。

## TTS

所有提供商实现 `tts(text, voice=None) -> wav_path`。也可直接给引擎传入同样接口的函数。
假实现返回一段 0.6 秒静音 WAV，供自动检查使用。使用假实现的合成素材场景里，人声位置只有静音；真实演示使用预生成 WAV。

Fish 只从当前进程环境读取 `FISH_API_KEY`。声线 ID 必须由配置传入，不提供内置 ID。
只用一个声音时，`voices` 里只配 `main` 就行；这时双人部分（`open` 带 `duo: true`、用第二个声音说话或操作）会返回 400，写明要先配置第二个声音。用 drama-3 实测过：开场和插入的两句都现场生成，44.1 kHz 单声道，用量按字符记进状态目录的 `usage.json`。

```json
{
  "server": {
    "tts": "fish",
    "voices": {
      "main": {"reference_id": "YOUR_REFERENCE_ID", "style": "", "speed": 1.0, "dry": false},
      "partner": {"reference_id": "YOUR_SECOND_REFERENCE_ID"}
    }
  }
}
```

调用 Fish 前预扣额度。明确的 HTTP 错误和未连接错误退回预扣；超时保留预扣，因为远端可能已计费。
缓存按文本、声线、速度、风格、模型和干声选项区分，同内容并发只发一次请求，先写临时文件再改名。
额度适用于一个进程，不提供多进程共享记账。

Kokoro 是可选依赖 `asmr-as-code[kokoro]`。没有安装时会清楚报错。
它使用本地 Python 包，调用前需另行准备运行环境及模型。首次建立 pipeline 时的模型获取行为由 Kokoro 管理。
每个声音可选 `kokoro_repo`，默认 `hexgrad/Kokoro-82M`。用 kokoro 0.9.4 实测过：实时推流时英文（`lang_code: "a"`）和中文（`"z"`，需要 misaki 的中文扩展）都能现场合成。

```json
{
  "server": {
    "tts": "kokoro",
    "voices": {
      "main": {"kokoro_voice": "af_nicole", "lang_code": "a", "speed": 1.0},
      "partner": {"kokoro_voice": "af_bella", "lang_code": "a"}
    }
  }
}
```

## 引擎配置

`engine` 支持 `asmr_as_code.engine.CFG` 中的所有键，嵌套字典按键覆盖。
直接调用引擎和离线渲染采用 `CFG` 的默认值。实时服务另有以下默认设置，可在 `engine` 中逐项覆盖。

| 配置键 | 默认值或用途 |
|---|---|
| `bed_lufs`、`voice_offset`、`duck_db` | `-28` LUFS、相对背景 `-1.5` LU、人声时背景压低 `6` dB |
| `bed_fade_in_ms`、`bed_fade_out_ms`、`voice_fade_in_ms` | `120`、`200`、`120` 毫秒 |
| `gap_before`、`gap_after`、`line_gap_s` | `0.5`、`0.6`、`0.8` 秒 |
| `search_s`、`onset_search_s` | 动作结束与新段起音搜索窗口，`4`、`10` 秒 |
| `dynamic_stroke_end` | 实时默认 `true`，离线默认 `false`。单轨停下和换工具时选择收笔时刻和淡出长度 |
| `protect_double` | 默认 `false`。动态收笔时，若有两段明显长停顿，降低动作中间短低谷的优先级。可能让连续两笔一起播完 |
| `async_bed` | 实时默认 `true`。单个后台线程预备音效。离线渲染始终同步加载 |
| `stage_transitions` | 实时默认 `true`，依赖 `async_bed`。提前准备开场、双轨和带台词的切换 |
| `yield_auto` | 实时默认 `true`。自动续播给手动操作让路 |
| `span_cache` | 实时默认 `pcm`，离线默认 `off`。每场最多缓存四个解码窗口。设为 `lufs` 只缓存响度 |
| `bed_levels` | 实时默认读取清单旁的 `<清单文件名去掉扩展名>.levels.json`。显式路径相对配置文件，`null` 关闭 |
| `trim_min_db`、`trim_max_db` | 音量调整边界，`-15`、`3` dB |
| `voice_model` | `ir:ku100-D-near`；也支持 `near`、`ku100` 和 `ir:<内置响应名>` |
| `far_cap_db` | `-30` dB，`null` 关闭 |
| `switch_move_s` | `2.5` 秒，`null` 关闭换边时的声像移动 |
| `peq`、`peq_makeup_db` | 默认关闭 PEQ；补偿增益默认 `3` dB |
| `talk_gap_ratio`、`talk_gap_jitter`、`talk_min_gap_s` | 闲聊间隔为上一句长度约 `2` 倍，浮动 `0.3`，至少 `12` 秒 |
| `main_voice` | `main`，须为配置中的声线名 |
| `pair_bed_db`、`pair_place_s`、`pair_apart_s` | 双轨每轨 `-3` dB，语音落点搜索 `0.8` 秒，拆分录音起点相隔至少 `45` 秒 |
| `paces`、`pace_window_s` | 四档聊天节奏的声音占比、回答与连说间隔；滑动窗口默认 `90` 秒 |
| `close_breath_gap_s` | 双轨结束语后 `0.6` 秒开始呼吸插入 |
| `pair_stagger` | 双耳拆分素材错开动作，窗口 `80` 秒，发声判定差 `30` dB |
| `pair_level` | 各耳跟随发声电平，窗口 `30` 秒、平滑 `10` 秒，最大修正 `12` dB |
| `mouth_pause` | 说话时暂停该耳口部工具，淡出 `250`、淡入 `400` 毫秒，语音后等待 `0.4` 秒 |
| `mouth_breath` | 呼吸周期检测、等待和下一口起点参数，详见 `CFG` 字典 |
| `pair_together` | 双轨呼吸间歇同步的次数、保持、淡变与阈值参数，详见 `CFG` 字典 |
| `tail_lift` | 默认 `null`；可按 `engine.TAIL_LIFT` 设置句尾轻音补偿 |

## 实时切换与响度索引

`open` 收到第一件工具和开场台词就开始准备。听众进入并等过 `OPENING_PAUSE_S` 后才允许播放。双轨手动换工具或换边会等两边准备好再交接，保留第二轨晚 300 毫秒进入的安排。切换带有台词时，还会等语音准备结束。等待期间旧声继续播放。如果准备好时已经错过收笔点，引擎会重新选点。

新手动指令可以取代仍在加载的切换，明确写进 `seq` 的步骤保留顺序。双轨只停一边时，另一边仍可完成切换。自动续播、同耳长素材续接和暂停后恢复仍有同步加载路径。

下列命令为 3 秒以上、最长 40 秒的素材预先测量响度。运行一次即可。更换素材后重新执行，下一场会读入新索引。第二个参数可指定输出路径，默认写到清单旁的 `catalog.mtokn.levels.json`。索引按本机文件身份匹配，无需分发。

```sh
python -m asmr_as_code.index_beds examples/catalog.mtokn.json
```

索引对不同起点的响度做插值。文件身份、时间范围、声道或远耳上限不匹配时回退到逐次测量。双轨拆分同一份双耳录音时会分别测量。需要恢复原有实时行为时，将以下设置合并到配置文件并重启服务。

```json
{"engine": {"async_bed": false, "stage_transitions": false, "yield_auto": false, "dynamic_stroke_end": false, "span_cache": "off", "bed_levels": null}}
```

### 动态收笔

单轨的 `stop` 和换到不同工具的 `bed` 从命令实际执行时刻预读 4 秒。最早 200 ms 后开始淡出。遇到明确的晚停顿时，淡出中点最晚可到 3.8 秒。换耳边界淡出 60 ms，普通边界 80 ms，没有明确边界时从 200 ms 开始淡出 220 ms。新工具沿用原起音搜索，间隔和续播位置仍从淡出开始时刻算。

`now` 仍按原规则优先出队。双轨、自动续播、同工具、`side`、口部工具和旧片剩余不足 4 秒时沿用原算法。若 `search_s` 或 `bed_fade_out_ms` 与默认值不同，也沿用原算法。

`timing` 可覆盖服务中的时间和节奏常量，键使用源码中的大写名称，例如：

```json
{"timing": {"OPENING_PAUSE_S": 1.5, "CLOSE_TAIL_S": 3}}
```

完整可覆盖集合：`LEAD_S`、`OPENING_PAUSE_S`、`LISTEN_FRESH_S`、`CLOSE_TAIL_S`、`CLOSE_MAX_S`、`CLOSE_MAX_PAIR_S`、`PREFILL_S`、`START_WAIT_S`、`ACTION_REMINDER_SIGMA`、`PAIR_SLEEP_MIN`、`PAIR_SLEEP_MAX`、`PAIR_SLEEP_CAP`、`PAIR_SLEEP_FLOOR`、`PAIR_LATE_EXTEND_MIN`、`ASLEEP_QUIET_MIN`、`ASLEEP_FOCUS_MIN`、`ASLEEP_LEFT_MIN`、`WINDDOWN_BEFORE_MIN`、`WINDDOWN_GRACE_MIN`、`DAY_LIVELY_MIN`。
空闲上限、等待开场上限、提醒中位数和场次上限在 `server` 节配置。
采样率和块大小固定为 48 kHz 和 100 毫秒。

## 真实素材的离线演示

仓库同时提供 MTO KN 原片剪辑和 Kokoro-82M 预生成人声，来源与使用条件见根目录 `ASSETS.md`。`examples/scene.zh.json` 与 `examples/scene.en.json` 各 90 秒，不需要模型、网络或密钥。

```sh
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1 nice -n 10 python -m asmr_as_code.simulate examples/scene.zh.json examples/out/demo.zh.wav --timeline examples/out/timeline.zh.json
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1 nice -n 10 python -m asmr_as_code.simulate examples/scene.en.json examples/out/demo.en.wav --timeline examples/out/timeline.en.json
```

场景顶层 `voice_dir` 相对于场景文件。中文用 `../assets/voice/zh-zf_xiaobei`，英文用 `../assets/voice/en-af_nicole`；换声线就把 `voice_dir` 指向另一份带 manifest 的目录。每句只写 `utterance: "01"` 到 `"06"` 和台词，渲染器从该目录 manifest 找 WAV，并核对台词。日文 `ja-jf_alpha` 目前仅有 01，尚无日文完整编排。

场景也可带 `engine` 配置，示例明确使用 `ir:ku100-D-near`、`far_cap_db: -30` 和关闭 PEQ。命令行 `--config` 中的引擎项优先于场景；各自路径仍相对于其文件。语音位置由 HRIR 处理，远耳上限用于单耳背景音效，并保留原引擎的噪声底保护与最大衰减逻辑，不能把配置的 -30 dB 当作全片每一采样点的声道差。

编排在零秒同时提交开场句和带第二句的左耳动作，后者排队等待。18 秒提交第三句插话，34 秒切换为右耳毛刷并播放第四句，54 秒停下并播放第五句及一口右耳吐气，65 秒开始双耳手指按摩，83 秒停下并播放第六句结束语。实际声波起止以时间线为准，动作收尾会推迟切换。

默认测试只用数学合成素材，真实检查显式开启：

```sh
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1 ASMR_REAL_ASSETS=1 nice -n 10 python -m unittest discover -v
```

`python -m tools.check_real_demo` 也可独立运行并重渲染两份演示，结果写到 `examples/out/real-demo-check.json`。`--existing` 只测已有演示。缺少素材时输出 `status: "skipped"` 和缺失路径，单元测试同时给出跳过原因。检查覆盖 20 段音效的方向与清单、13 份人声的哈希和格式、两份成片的 90 秒时长、有限样本、峰值低于 0.95，以及 -40 到 -20 LUFS 的演示响度范围。成片中的每段背景另避开语音与淡变区间检查耳朵方向。时间线格式见 `timeline-format.md`。

渲染使用 `nice` 并将数值库限制为单线程，ffmpeg 解码和响度滤镜也限制为单线程。输出和证据写入已忽略的 `examples/out/`，源音效与人声在 `assets/` 中随仓库保留。
