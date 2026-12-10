# 离线时间线格式

`python -m asmr_as_code.simulate 场景.json 输出.wav --timeline 时间线.json` 输出 UTF-8 JSON，当前版本为 `version: 1`。时间单位为秒，区间按开始时刻排序，采用左闭右开区间。

## 顶层字段

| 字段 | 含义 |
|---|---|
| `version` | 格式版本，目前为 1 |
| `duration` | 成片时长，秒 |
| `sample_rate` | 引擎采样率，目前为 48000 |
| `limiter_delay_s` | 输出限幅器的固定延迟，目前为 0.005 秒 |
| `far_cap_db` | 本次引擎的单耳音效远耳上限设置 |
| `commands` | 用户提交命令的时刻与引擎实际调度时刻 |
| `intervals` | 动作、语音、单次音效和插入的实际播放区间 |
| `marks` | 按提交时间排序的原事件，兼容旧输出 |
| `lines` | 旧版语音占用列表，`t` 是限幅前起点，`s` 含附加吐气和间隔，仅为兼容保留 |

`intervals.start/end` 已加上限幅器延迟，并裁到成片范围。`commands.requested_at/executed_at` 属于引擎调度时钟，未加限幅延迟。数值保留六位小数，舍入误差小于一个采样点。

## 命令

`commands` 每项含 `event_id`、`requested_at`、`executed_at`、`cmd` 和 `pace`。`event_id` 对应 `marks` 中从零开始的序号。`executed_at` 表示引擎处理命令的时刻，声音还可能等待当前动作自然结束或前一句结束。

尚未调度的命令为 `executed_at: null`。只有节奏设置的事件没有音频调度时刻。`seq` 中多步共享事件 ID，`executed_at` 是最先处理的一步；各步声音仍有独立区间。

## 播放区间

所有项包含 `kind`、`start`、`end`、`event_id`、`side`、`tool`。`event_id: null` 表示引擎自动续播等内部动作。没有关联工具时 `tool: null`。

| `kind` | 额外字段和含义 |
|---|---|
| `bed` | 一个实际背景片段，含 `source` 素材 ID 和 `source_start` 文件内起点；停止淡出也在区间中。自动续播会产生新片段 |
| `voice` | 单句语音，含 `text`、`utterance`、`voice`、`clip`、`op`、`mode`、`model`；不包括后接吐气和间隔 |
| `shot` | 附加单次音效，`source` 为文件名，`tool` 为类型，例如 `breath`；`mode` 对应所属命令 |
| `insert` | 插入语音的总占用，含后接单次音效和间隔；与同一事件的 `voice`、`shot` 重叠，展示时不要当作重复音轨 |

`side` 通常是 `L`、`R` 或 `both`，正前方的人声是 `C`。使用移动近场 HRIR 的语音为 `moving`，另含 `from_side`、`to_side`（可以是 `C`）和 `move_s`。固定位置以实际选中的语音变体记录。`voice.clip` 相对于素材清单目录；`source_start` 基于仓库内剪好的文件，不是原始视频，原视频区间见素材 manifest。

例如，插话在 18 秒提交，寻找背景的较安静落点后可在 18.815 秒开始。其 `commands.executed_at` 是 18，`voice.start` 和 `insert.start` 则是 18.815。排队语音等待前面的命令，提交时刻与实际开始时刻通常相差更大。

## 测量边界

区间表示引擎安排的波形范围，包含语音文件自身的静音与 HRIR 尾部，不是语音活动检测。动作结束包含淡出；两个片段可重叠或留短间隔。成片外的尾部裁去。

记录器复用实时引擎的混音决策，不从日志推断时间。当前示例和回归覆盖单轨排队、插入、换边、自动续播、停止和附加单次吐气。双轨的闲聊裁切、双人收尾和口部工具暂停不在本次时间线验收范围。波形区间内的口部暂停或静音不会再拆成子区间。
