# 素材工具

从仓库根目录用 `python -m tools.<名称>` 运行，各脚本开头也有用途和命令示例。

| 工具 | 用途 | 示例参数 |
|---|---|---|
| `make_demo` | 合成两耳键盘、轻敲和呼吸候选，并生成清单 | `--output-dir examples/out` |
| `kbd_synth` | 合成带击键、松键和短房间反射的键盘声 | `--seconds 3 --out examples/out/keyboard.wav` |
| `thud_synth` | 合成抽屉和椅子声 | `--out-dir examples/out/thuds` |
| `sides` | 测量声道响度、相关度和频谱中心，标出耳朵变化 | `examples/out/demo.wav --json examples/out/sides.json` |
| `shot_groups` | 根据互相关为单次音效分组 | `examples/out/shots.json --root examples/out --dry` |
| `breathscan` | 根据低频和持续时间给出呼吸候选与安静区间 | `examples/out/demo.wav --min 1 --segments examples/out/sides.json` |
| `voicecheck` | 测量语音的有声音高占比、LUFS 和频谱中心 | `examples/out/keyboard.wav` |
| `harsh` | 测量指定 PEQ 削减频带的能量占比 | `examples/out/demo.wav --peq examples/peq.txt` |
| `busy_measure` | 测量一个活动层的发声区间及相对背景的响度 | `examples/out/demo.npz examples/out/timeline.json --layer voice` |
| `stream_load` | 启动假 TTS 真服务，测空闲和实际拉流时的 CPU、RSS | `--phase-s 10 --json examples/out/load.json` |
| `mix` | 兼容离线分层脚本，按音频文件与时间混音 | `SCRIPT.json OUT.wav` |
| `peq` | 给 WAV 应用 PEQ | `IN.wav examples/peq.txt OUT.wav` |
| `build_demo_page` | 渲染中英两场演示的时间线，生成演示页里 90 秒那段的 `docs/demo/data.js`；`--check` 只检查是否过期 | `--timelines examples/out` |

`breathscan` 的候选也可能是低频摩擦，`voicecheck` 的有声占比只是一种音高指标。
`harsh` 的阈值是听感筛查提示，需结合实际试听，不能代替听力或设备测量。
`busy_measure` 读取 `bed` 和指定活动层，不依赖任何场景实现；可用 `turns` 给出每次活动的开始和结束时间，格式见脚本开头。
`stream_load` 的 CPU 百分比按单核归一化，只测本次短时采样窗口。

`shot_groups` 不带 `--dry` 会修改传入索引，并先写时间戳备份。`--root` 指定音频路径的基准目录。
所有工具默认输出到工作目录或明确指定的目录，不读取额外的录音库。
