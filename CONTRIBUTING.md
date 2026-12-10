# 参与贡献

[English](#english)

谢谢你愿意帮忙。下面这几样都欢迎：

- bug 报告和修复；
- 新的 TTS 实现（接口见 [docs/configuration.md](docs/configuration.md) 的 TTS 一节）；
- 素材处理和测量脚本（`tools/`）；
- 文档：改正、补例子、翻译；
- 新的演示编排，或者许可清楚、可以公开转发的素材。

大一点的改动（新命令、改变现有行为、加依赖），先开一个 issue 说一下想法，免得白做。

## 开发环境

需要 Python 3.9+、numpy、scipy，以及外部程序 ffmpeg。

```sh
python -m pip install -e .
python -m unittest discover                      # 只用合成素材，不需要音频设备
ASMR_REAL_ASSETS=1 python -m unittest discover   # 加上真实素材的检查（渲染两份演示）
```

## 写代码

- **依赖**：核心包只用标准库、numpy 和 scipy。可选功能（比如某家 TTS）放进 `pyproject.toml` 的 optional-dependencies，没装时给出清楚的报错。
- **测试**：改行为就要有测试。修 bug 时先写一个在修复前会失败的测试，再修。测试只用合成素材或仓库里已有的素材，不联网、不需要 key。
- **语言**：代码注释和标识符用英文；`docs/` 下的文档用中文，README 有中英两版，改了一版请顺手改另一版（不会写的那版可以在 PR 里说，我们来补）。
- **服务和命令**：`POST /cmd` 的输入在入口就检查，不合法的直接返回 400 和原因，不能先回成功再在后台报错；一串命令（`seq`）要么全部执行、要么都不执行。
- **密钥**：key 只从环境变量读，不写进代码、配置示例、测试或日志。

## 素材

素材进仓库前，请确认：

- 许可允许公开转发（比如 CC0、CC BY），或者原作者明确允许；
- 在 [ASSETS.md](ASSETS.md) 里写清楚来源、作者、链接、许可原文和查看日期；
- 人声：用的 TTS 声音或录音，许可要允许公开发布；不收未经本人同意的真人声音克隆；
- 只放用得到的片段，不放整条原始音频。

MIT 只覆盖代码，素材按各自的许可。

## 提 PR

1. fork 之后从 `main` 开一个分支。
2. 一个 PR 做一件事，描述里先说解决什么问题，再说怎么做的、怎么验证的。
3. 提交前跑一遍 `python -m unittest discover`；CI 会在 Python 3.9 和 3.12 上再跑一次。
4. 改了命令、配置或时间线格式，同步改 `docs/` 里对应的文档。

## 报 bug

用 issue 的 bug 模板，写上：运行的命令、配置（去掉 key 和声音 ID）、看到了什么、期望什么，以及 `state_dir` 里相关的日志片段。

安全问题请不要开公开 issue，见 [SECURITY.md](SECURITY.md)。

## 许可

提交的代码按本仓库的 [MIT License](LICENSE) 授权。

---

## English

Thanks for helping. Bug reports and fixes, new TTS providers, tools for preparing sounds, docs (fixes, examples, translations), new demo scenes, and assets with a clear licence that allows redistribution are all welcome. For bigger changes (new commands, changed behaviour, new dependencies), please open an issue first.

**Setup**: Python 3.9+, numpy, scipy and ffmpeg. `python -m pip install -e .`, then `python -m unittest discover` (synthetic sounds only) or `ASMR_REAL_ASSETS=1 python -m unittest discover` (also renders the two demos).

**Code**:
- the core package uses only the standard library, numpy and scipy; optional features go into optional-dependencies with a clear error when missing;
- a behaviour change needs a test, and a bug fix starts with a test that fails before the fix; tests need no network and no keys;
- comments and identifiers in English; `docs/` is in Chinese, and the README has Chinese and English versions — update both if you can, or say so in the PR;
- `POST /cmd` checks its input up front and answers 400 with the reason; a `seq` runs all its steps or none;
- keys come from environment variables only.

**Assets**: the licence must allow public redistribution (e.g. CC0, CC BY) or the creator must have allowed it; add source, author, link, licence text and the date you checked to [ASSETS.md](ASSETS.md); voices need a licence that allows publishing, and no voice clones of real people without their consent; include only the clips you use. MIT covers the code only.

**Pull requests**: branch from `main`, one change per PR, lead with the problem, then how you solved and checked it. CI runs the tests on Python 3.9 and 3.12. Update `docs/` when commands, settings or formats change.

**Bugs**: use the bug report template (command, config without keys or voice IDs, what you saw, what you expected, related log lines). Security issues: see [SECURITY.md](SECURITY.md).

Contributions are licensed under the [MIT License](LICENSE).
