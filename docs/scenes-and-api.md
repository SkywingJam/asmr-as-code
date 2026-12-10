# 编排与 HTTP 命令

离线场景由时长、随机种子和事件列表组成，`t` 为从零开始的秒数：

```json
{
  "duration": 30,
  "seed": 7,
  "catalog": "catalog.json",
  "events": [
    {"t": 0, "cmd": {"op": "bed", "tool": "keyboard", "side": "L"}},
    {"t": 10, "cmd": {"op": "side", "side": "R"}},
    {"t": 25, "cmd": {"op": "stop", "now": true}}
  ]
}
```

`catalog` 相对于场景文件，`--catalog` 可覆盖。离线渲染使用与实时服务相同的引擎，按 100 毫秒块推进。
事件执行前会等待该命令的 TTS 准备好；准备失败会报错，避免生成缺失语音的演示。
语音可指定 `clip`，也可指定 `text` 使用假 TTS。`clip` 路径相对于素材清单目录，也接受绝对路径；服务不限制可读的目录，只应给可信的调用方使用。
离线命令支持 `--config`、`--stems` 和 `--timeline`。当前离线适配器默认使用假 TTS；付费与本地模型由服务或自定义引擎调用。

场景顶层可写 `pair: {"ear":"R","partner":"partner","pace":"easy"}` 打开双轨会话。
事件也可以写 `{"t":10,"pace":"quiet"}` 更改聊天节奏。

## 服务流程

`POST /cmd` 接收 JSON 对象。`open` 后进入 `ready`，此时只推静音。
浏览器或客户端开始拉 HLS 播放列表后，服务进入 `opening`，等待开场间隔，再播放开场白与音效，进入 `live`。
`end` 会等待动作收尾与结束语，然后关闭切片和编码器。

| 命令 | 用法 |
|---|---|
| `open` | `{"op":"open","tool":"keyboard","side":"L","say":{"text":"Hello"}}`；可选 `duo: true`、`mode: "day"` 或 `"sleep"` |
| `end` | 可带 `say` 结束语 |
| `bed` | `tool` 与可选 `side`，等待当前动作结束后换工具 |
| `side` | 可选 `side: "L"` 或 `"R"`，省略时换到另一耳；可带 `say`；暂停时只更新恢复目标，等 `resume` 再播放音效 |
| `say` | 非空字符串 `text` 或 `clip`；`mode: "insert"` 在语音准备好时插入，省略或 `"queue"` 时排队 |
| `talk` | `lines: ["line one", "line two"]`，最多四段，按聊天节奏依次说 |
| `stop` / `resume` | 停下或继续；`stop` 可带 `say` |
| `swap` | 双轨会话交换两条耳道轨，也可带 `say` |
| `trim` | `db` 为相对调整量，限制在引擎配置的上下界内 |
| `seq` | `steps` 最多四步，整串的命令、操作者和嵌套语音字段全部通过检查后才入队；任何一步不合法，整串拒绝；开启新音效后只可再接 `say` |
| `hold` / `release` | 暂停等待中的 `talk` 闲聊、恢复；`hold` 可给 `s`，默认 90 秒；明确发送的 `say` 和后续动作照常执行 |
| `listener` | 听众状态提示：表示听众刚有互动（`seen: false` 时不记互动），可带 `focus: true/false`（为 true 时安静 `ASLEEP_FOCUS_MIN` 分钟即视为睡着，否则用 `ASLEEP_QUIET_MIN`）；`mode: "sleep"` 的双轨会话据此判断听众是否睡着、调整时长。`hold` 也算一次互动 |

双轨会话的 `mode` 省略时按本地时间决定：21 点到 5 点为 `sleep`（随机目标时长，听众安静后逐步收尾），其余为 `day`（不定时收尾）。

`POST /cmd` 在接受命令前校验字段。缺少 `text` 和 `clip` 的 `say`、非字符串的语音字段、非法 `side`、未知的 `say.mode`、清单里没有或当前会话不可用的 `tool` 都返回 HTTP 400，响应中的 `error` 写明原因。`side` 命令只接受 `L`、`R` 或省略；`bed` 另可用 `both` 和 `keep`，素材必须支持目标耳朵。说的话（`say`、`talk`、命令里的 `say`）还可以用 `C`：在正前方说，用 KU100 弧形 HRIR 的 0°，响度和贴耳的话一样；音效和吹气没有正前方的录音，用 `C` 会返回 400。`C` 的话后面接吹气时 `then.side` 要写 `L` 或 `R`。换边（`side`、`bed`，双人场次的 `swap`）时，这句话从同一个声音上一句所在的位置（包括 `C`）沿弧线移到新位置；上一句已经在 `C`、这句也写 `C` 的，就留在正前方。第二个声音在还没成对的场次里也可以写 `C`，它不跟着换边移动。`seq` 使用同一套校验，失败时不入队任何步骤，也不开始准备语音。素材文件读取、解码和 TTS 调用仍在准备语音时进行，运行时失败会记录到状态历史。

单轨暂停时可多次发送 `side`，最后选中的工具与耳朵留作恢复目标，`paused` 保持 `true`，直到 `resume`。附带的 `say` 仍可说出，音效保持暂停。双轨换边同样保持各轨原有的暂停状态。

主声线默认 `main`，第二声线默认 `partner`，由配置指定。
单轨会话中第二声线必须写 `voice` 和 `side`。双轨会话用 `who` 选择操作者，语音固定落在操作者的耳朵。
带另一声线的语音准备成功后，允许使用标为 `duo_only` 的素材。

```json
{
  "op": "say",
  "text": "A silent test line",
  "mode": "insert",
  "side": "L",
  "then": {"shot": "breath", "gap": 0.25, "side": "same"}
}
```

`then` 支持单次音效类型、耳朵、间隔、`offset_db`、`fade_in_ms` 和 `fade_out_ms`。
跟随换边的主声线会移动到目标耳朵；单轨会话中明确指定了耳朵的第二声线留在原耳。

GET 接口：

- `/` 为原生 HLS 音频播放页。
- `/state` 返回会话、队列、正在播放的工具、声音占用、音量、用量、编码器和 epoch。
- `/tools` 返回可用工具；`?duo=1` 查看双轨可用工具。
- `/events?after=N` 返回 `{next, events}`，事件编号在同一状态目录的服务重启后继续。`opened` 事件的 `listener_present` 表示开场时是否已有听众在拉流；`action_reminder` 事件是提醒控制方（发命令的人或 AI）：同一个动作已经持续较久，附带已用和未用的工具，等待时间见 `configuration.md`。配置了 `notify_url` 时，事件同时 POST 到该地址。
- `/hls/session/live.m3u8?e=<epoch>` 为播放列表，`/hls/live.m3u8` 是兼容路径。分片路径在播放列表内。

命令可以携带 `session: {"epoch":"...","id":1}`。服务会拒绝已经结束或被另一场替代的会话命令。
浏览器页使用原生 HLS，自动检查通过 HTTP 拉取并解码 HLS，不要求音频设备。

## 预生成人声与时间线

离线场景可选 `voice_dir`，其中的 manifest 将语音 `utterance` 映射到 WAV，换同语言的声线只需修改这一个目录值。每句 `text` 必须与 manifest 一致。也支持在场景顶层设置 `engine`；`--config` 的同名引擎项优先。完整示例是 `examples/scene.zh.json` 和 `examples/scene.en.json`，配置细节见 `configuration.md`。

`--timeline` 现在输出版本 1 的实际播放区间，同时保留旧 `marks`、`lines`。排队、插入、动作、逐句人声、移动声像和单次吐气分别记录，字段与时钟边界见 `timeline-format.md`。
