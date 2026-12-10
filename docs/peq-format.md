# PEQ 格式

使用 Equalizer APO 文本格式的子集，UTF-8 编码。示例 `examples/peq.txt` 是手写的说明数据，没有针对任何耳机测量或校准。

```text
Preamp: -3 dB
Filter 1: ON PK Fc 8000 Hz Gain -2 dB Q 1
Filter 2: ON LS Fc 120 Hz Gain 1 dB Q 0.707
```

支持 `PK`、`PEQ`、`LS`、`LSC`、`HS`、`HSC`。`OFF` 的滤波器会忽略。
`PK` 和 `PEQ` 需要 Q；搁架滤波器省略 Q 时默认约为 0.707。
`#` 开头的整行是注释。频率要求高于 0 且低于 24000 Hz，Q 必须大于 0。

实时混音保留滤波状态，整段信号通过滤波器后才限幅。引擎内部使用 48 kHz。
配置 `engine.peq` 为文件路径即可启用；`null` 关闭。
`engine.peq_makeup_db` 默认 3 dB，用于滤波前增益补偿，可以改成 0。

```json
{"engine": {"peq": "peq.txt", "peq_makeup_db": 0}}
```

离线处理一个 WAV：

```sh
python -m tools.peq examples/out/demo.wav examples/peq.txt examples/out/demo-eq.wav
```
