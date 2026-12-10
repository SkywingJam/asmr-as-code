# 素材清单格式

引擎读取 UTF-8 JSON。清单所在目录是 `sources[].file` 和 `shots` 的基准目录，支持相对路径和绝对路径。
演示清单在 `examples/catalog.json`，只引用合成文件。先运行：

```sh
python -m tools.make_demo
python -m asmr_as_code.simulate examples/scene.json examples/out/demo.wav
python -m asmr_as_code.server --config examples/config.json
```

`make_demo` 在 `examples/out/` 生成素材，以及一份可独立使用的 `catalog.json` 和 `shots.json`。
版本控制中的 `examples/catalog.json` 指向这些输出。全套演示不需要原始录音或 TTS 密钥。

```json
{
  "tools": {
    "keyboard": {"zh": "合成键盘", "calm": 1}
  },
  "sources": [
    {
      "id": "keyboard-L",
      "file": "out/keyboard-L.wav",
      "status": "approved",
      "spans": [{"tool": "keyboard", "side": "L", "start": 0, "end": 45}]
    }
  ],
  "shots": "out/shots.json"
}
```

| 字段 | 含义 |
|---|---|
| `tools` | 工具 ID 到显示信息的映射。ID 供 `bed` 命令引用 |
| `tools.*.zh` | 显示名；省略时使用 ID |
| `tools.*.calm` | 显示顺序，越小越靠前，默认 99 |
| `tools.*.feel` | 可选的声音描述，由 `/tools` 返回 |
| `tools.*.offered` | `false` 时不在服务的工具列表出现，适合仅用于单次插入的素材 |
| `tools.*.pair` | `"split"` 允许双耳素材按声道拆给两条耳道轨；只适用于两侧各自有完整动作的录音 |
| `tools.*.pair_level` | `"sounding"` 让拆分素材按各耳实际发声段跟随电平 |
| `tools.*.mouth` | `true` 启用口部工具的说话避让和呼吸周期调度 |
| `sources[].id` | 稳定且唯一的素材 ID，用于续播位置和事件 |
| `sources[].file` | ffmpeg 能解码的本地文件。解码后统一为 48 kHz 双声道 |
| `sources[].status` | `approved` 或 `trial` 可播放；`duo_only` 只供双声线会话；其他状态不会载入 |
| `sources[].bed_db` | 响度对齐后再加的 dB，默认 0 |
| `sources[].fade_in_ms` | 素材需要更长起音时指定；引擎取它与全局起音淡入的较大值 |
| `sources[].spans` | 可用片段，秒数基于原始文件；同一文件可以包含多个工具或方向 |
| `spans[].tool` | 必须对应 `tools` 中的工具 ID |
| `spans[].side` | `L`、`R` 或 `both` |
| `spans[].start/end` | 起止秒数，要求 `0 <= start < end`，并落在文件时长内 |
| `spans[].off` | `true` 时跳过这一段 |
| `spans[].trial` | 标记试用段，由工具列表展示 |
| `spans[].bed_db` | 该段的电平修正，优先于素材级 `bed_db` |
| `shots` | 可选的单次音效索引路径，默认在清单目录找 `shots.json` |

单次音效索引按类型组织，条目的 `file` 相对于 `shots.json` 自己所在目录：

```json
{
  "breath": [
    {"file": "breath-L.wav", "side": "L", "pair": true, "src": "generated-0"},
    {"file": "breath-R.wav", "side": "R", "pair": true, "src": "generated-1"}
  ]
}
```

`off: true` 会禁用单条音效。`pair: true` 表示音效包含完整的吸气、停顿和呼气，供双耳收尾使用。
`src` 为原始动作分组。不同耳的收尾从不同分组挑选，避免同一口气被重复播放。
`tools.shot_groups` 可用波形相关度为现有索引写入分组。演示里的两口气由不同噪声种子合成。

双耳单人会话直接使用 `both` 的立体声；双轨会话需要每耳都有对应单耳片段，或者显式标记 `pair: "split"`。
远耳处理按 `engine.far_cap_db` 限制单耳素材的串音。上面的合成清单不含真人音色。

## MTO KN 演示清单

`examples/catalog.mtokn.json` 收录 16 个持续音效片段，路径指向 `assets/mtokn/`。每段使用剪辑后文件的 `0..duration_s`，保留 manifest 的工具、耳朵、`catalog_status` 和 `catalog_bed_db`；未写响度备注的段按 0 dB。原视频秒数与声音特点留在 manifest。

`binaural_pick` 保留 `duo_only`，单人演示不使用它。`breath` 不在工具和背景 sources 中，只在 `examples/shots.mtokn.json` 收录 4 口独立吐气，每条为 `pair: false`，不用于需要完整吸气和吐气的双人结束调度。

数学合成清单 `examples/catalog.json` 和 `tools.make_demo` 保持独立，默认 CI 不加载真实录音。预生成人声和音效的许可边界见 `ASSETS.md`。
