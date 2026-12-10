# 阶段 2 抽取记录

## 文件对应

| 原模块 | 当前模块与处理 |
|---|---|
| `live/engine.py` | `asmr_as_code/engine.py`，保留块混音、排队、插入、动作交接、双轨、呼吸和限幅；声线用通用 ID，素材路径基于清单，单次音效路径基于索引目录 |
| `live/server.py` | `asmr_as_code/server.py`，保留会话和单路 HLS；提取 TTS，去掉氛围档与双路运行依赖；加入配置、输入长度限制、退出时编码器清理 |
| `tools/mix.py`、`tools/peq.py` | 核心代码在包内，同名 `tools` 模块提供可运行入口；响度测量改为 ffmpeg EBU R128，PEQ 使用 RBJ 公式 |
| `live/simulate.py` | `asmr_as_code/simulate.py`，只保留通用命令场景、双轨、分层输出和时间线；离线使用假 TTS 或传入的 clip |
| `live/check_duo.py` | 改写为 `tests/test_core.py` 和 `tests/test_http.py`，使用现场合成素材；覆盖选定的双轨和队列行为，没有照搬原检查全集 |
| `tools/sides.py`、`shot_groups.py`、`breathscan.py`、`voicecheck.py`、`harsh.py` | 保留测量逻辑；索引、标签、PEQ 和清单改为通用参数；去掉固定素材与私有分析位置 |
| `tools/busy_measure.py` | 改为测指定活动层与背景，不再依赖氛围运行时 |
| `tools/stream_load.py` | 保留 CPU、RSS 和拉流测量；只用合成清单测单会话流 |
| `tools/kbd_synth.py`、`thud_synth.py` | 保留合成算法，默认输出改至示例目录；键盘房间卷积使用 FFT |

新增 `config.py`、`tts.py`、`loudness.py`、`tools/make_demo.py`、配置与格式文档。
引擎增加两个边界处理：静音语音移动时不再使用无限大的响度增益；短语音淡入淡出不超过素材长度。
只有前置增益、没有滤波器的 PEQ 也能实时处理。

默认混音参数保留原值。通用入口改用 loopback 的 8000 端口、默认假 TTS、默认关闭 PEQ；不携带任何个人耳机曲线。
引擎完整默认值和配置项见 `configuration.md`，清单与路径语义见 `catalog-format.md`。

## GPL 对照

对照本地 GPL 参考实现 `asmr_binaural.py`，检查 15 个来源文件，包含引擎、服务、模拟、双轨检查和 11 个工具模块。
去掉注释与文档字符串后，对比函数 AST 和连续 token；没有完全相同的函数 AST。
最长连续 token 匹配为 28 个，内容是 `subprocess.run(...).stdout` 和 `np.frombuffer(...).reshape(...)` 的常见解码写法。
另一个 22 token 匹配是三点滑动平均。逐段查看这些匹配及空间混音后，没有识别出需从本次抽取中重写或移除的实质函数。

固定位置的响应卷积使用 scipy 的线性卷积；移动声像使用加窗帧的重叠相加与响应表插值。
参考实现的直接声渲染使用分数时延、重叠保留和块间滤波响应淡变，没有搬入这些函数。
本次代码不导入或执行 GPL 工具。房间模拟和氛围模块未纳入。
IR 渲染结果按提供的数据许可和来源单独署名，见根目录 `ASSETS.md`。

机器对照输出在 `examples/out/gpl-overlap.json`。上述结论来自本地源码比较，没有审计上游完整开发历史。

## 验证范围

最终检查计划 29 项，执行 29 项，有效 29 项，0 失败、0 跳过。
包括双轨限制、声线准备成功与失败、整串拒绝、实时插入、双耳交换、停下后换耳再继续、静音与非有限音频、移动 HRIR、远耳上限、PEQ 连续滤波、额度和缓存，以及真 HTTP 与真 ffmpeg 的 HLS 会话。
服务检查实际拉取并解码非静音 HLS，检查关闭后清理切片，再开下一场。

额外执行 11 个工具的实际处理命令，最终全部退出 0。生成 30 秒、48 kHz、双声道演示 WAV。
运行时为指定虚拟环境的 Python 3.15.2、numpy 2.5.5、scipy 1.18.1。
用本机 Python 3.9.6 对 25 个 Python 文件做语法解析，全部通过。没有在 Python 3.9 环境执行音频测试。

故意将双轨素材限制改为无条件允许后，一项新检查失败，退出 1；恢复后退出 0。
另有静音换边回归的修复前失败和修复后通过记录。
日志、工具结果、IR 字节核对和 WAV 参数在 `examples/out/`。该目录不纳入版本控制。

5 个 IR 二进制文件与允许迁移的来源逐字节一致，数组均为有限数值。`README.json` 保留测量出处与参数，重新写成通用说明。
公开源码和输出目录完成文本敏感信息扫描，没有匹配；扫描不包含 Git 内部文件和 Python 缓存。

## 尚未验证

- 没有调用真实 Fish 服务；测试使用桩验证缓存、计费和明确错误退款。
- 阶段 2 抽取时未安装或运行 Kokoro；之后用 kokoro 0.9.4 实测过实时合成。后续已接入 staging 提供的预生成人声与真实音效，接入未重新运行生成模型，来源和许可见 `ASSETS.md`，复现命令见 `configuration.md`。
- 已在 Python 3.15.2 的全新虚拟环境里 `pip install .`：装上 numpy 与 scipy，`asmr-render --help`、`asmr-serve --help` 可运行，包内 6 个 IR 文件与源码逐字节一致，安装后渲染 `examples/scene.en.json` 成功；在该环境从仓库根目录跑测试，35 项中 34 项通过、真实素材那项默认跳过。没有在 Python 3.9 上安装，没有上传到 PyPI。
- 没有浏览器、手机、耳机真机测试，没有长时间浸泡测试。
- 没有执行源项目旧检查全集，也没有运行未纳入的氛围模块。
