# 安全

[English](#english)

## 使用前提

推流服务是给**可信的本地调用方**用的：

- 默认只监听 `127.0.0.1`；
- `POST /cmd` 没有身份认证，能控制当前会话；
- `clip` 可以读本机上任意路径的音频文件；
- `hls` 目录在启动和停止时会被清空。

把服务绑到局域网或公网之前，请自己在前面加认证（比如反向代理），并把 `hls` 设成专用目录。

## 报告安全问题

请用 GitHub 的私密报告：仓库页面 **Security → Report a vulnerability**，不要开公开 issue。写上影响的版本或提交、复现步骤和可能的后果。我们会尽快回复。

---

## English

**Assumptions**: the streaming server is meant for a **trusted local caller**. It listens on `127.0.0.1` by default; `POST /cmd` has no authentication and controls the current session; `clip` can read an audio file at any path on the machine; the `hls` directory is emptied on start and stop. Before binding it to a LAN or the internet, put authentication in front of it (e.g. a reverse proxy) and give `hls` a dedicated directory.

**Reporting**: please use GitHub's private reporting (**Security → Report a vulnerability** on the repository page) rather than a public issue. Include the affected version or commit, steps to reproduce and the possible impact.
