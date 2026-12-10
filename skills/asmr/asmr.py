"""Control an asmr-as-code stream from the command line (for AI agents and people alike).

The service address comes from ASMR_URL (default http://127.0.0.1:8000).
ASMR_WHO (optional): the voice id this copy speaks and acts as in a duo session, e.g. the second voice's id.

python3 asmr.py <command> ...
  tools [--duo]                       what can be played, calmest first; --duo: what a duo session can play
  open <tool> [L|R] ["opening line"] [--duo] [--sleep|--day]
                                      start a session and print the link for the listener
  say "line" [L|R|C] [--insert] [--fresh] [--breath] [--voice ID]
                                      say a line (queued after the current action; --insert: as soon as it is ready;
                                      --fresh with --insert: drop the talk lines still waiting)
  bed <tool> [L|R] ["line"] [--breath]   change tool after this stroke (no ear: keep the current one)
  side [L|R] ["line"] [--breath]      other ear (or the one given); a line moves with the voice
  swap ["line"] [--breath]            duo session: the two voices change ears, tools going with them
  stop ["line"] [L|R|C] [--breath] [--voice ID]   pause the sounds after this stroke
  resume                              go on
  talk "part" ["part" ...] [L|R|C] [--voice ID]   up to 4 parts said one by one while this action goes on
                                      C: a line straight in front, not at an ear (lines only: sounds and breaths are recorded at an ear)
  hold [seconds] | release            hold the waiting talk while you answer the listener / let it go on
  quieter | louder                    sounds 3 dB down / up (voices stay)
  end ["closing line"] [--breath]     finish
  status                              what is playing, whether the listener is listening, what is waiting
  events [--after N]                  what the service reported (reminders, listening, closed); prints the next N
  <step> then <step> [then ...]       up to 4 of say / stop / bed / side / resume / talk / swap as one transition
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

URL = os.environ.get("ASMR_URL", "http://127.0.0.1:8000").rstrip("/")
WHO = os.environ.get("ASMR_WHO", "").strip() or None
SIDES = {"L": "左耳", "R": "右耳", "C": "正前方", "both": "两耳"}
SIDE_WORDS = {"L": "L", "R": "R", "C": "C", "LEFT": "L", "RIGHT": "R", "CENTER": "C", "CENTRE": "C", "左": "L", "右": "R", "左耳": "L", "右耳": "R", "正中": "C", "正前方": "C"}
STEPS = ("say", "bed", "side", "stop", "resume", "talk", "swap")
SESSION = {"off": "没开", "ready": "等听众点开始", "opening": "正在开场", "live": "进行中", "closing": "在收尾"}


def fail(message):
    sys.stderr.write(message.rstrip() + "\n")
    sys.exit(1)


def call(path, body=None):
    if path == "/cmd" and WHO and isinstance(body, dict) and "who" not in body:
        body = dict(body, who=WHO)
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
    req = urllib.request.Request(URL + path, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            reason = json.loads(raw or b"{}").get("error") or ""
        except ValueError:
            reason = raw.decode("utf-8", "replace").strip()
        fail("没成功（HTTP %d）：%s" % (e.code, reason.split(": ", 1)[-1] if reason else str(e)))
    except (urllib.error.URLError, OSError) as e:
        fail("连不上推流服务 %s（%s）。确认服务在跑，或者设好 ASMR_URL。" % (URL, getattr(e, "reason", e)))


def side_of(a):
    return SIDE_WORDS.get(a.strip().upper())


def pop_option(args, name):
    """(args without `name VALUE`, VALUE or None)."""
    out, value, it = [], None, iter(args)
    for a in it:
        if a == name or a.startswith(name + "="):
            if value is not None:
                fail("%s 只能写一次" % name)
            value = a.split("=", 1)[1] if "=" in a else next(it, None)
            if value is None or not value.strip():
                fail("%s 后面要写一个值" % name)
            value = value.strip()
        else:
            out.append(a)
    return out, value


def parse(args, flags=(), texts=1, sides=True):
    """(texts, side, flags given); anything unknown stops with a message."""
    out, side, given = [], None, set()
    for a in args:
        if a.startswith("--"):
            if a not in flags:
                fail("不认识的选项：%s（这里可以用：%s）" % (a, " ".join(flags) or "无"))
            given.add(a)
        elif sides and side is None and len(a.strip()) <= 5 and side_of(a):
            side = side_of(a)
        else:
            out.append(a)
    if len(out) > texts:
        fail("多了参数：%s。%s" % (" ".join(out[texts:]), "一句话放在一对引号里。" if texts else "这个命令后面只能跟耳朵：L 或 R（说的话还可以是 C）。" if sides else "这个命令后面不带别的。"))
    return out, side, given


def line_of(args, flags=("--breath",)):
    texts, side, given = parse(args, flags)
    line = {"text": texts[0]} if texts and texts[0].strip() else None
    if line and side:
        line["side"] = side
    if line and "--breath" in given:
        line["then"] = {"shot": "breath", "side": "same"}
    return line, side, given


def talk_args(args):
    """(parts, ear): the ear only as the last argument, L, R or C, so a part is never taken for one."""
    for a in args:
        if a.startswith("--"):
            fail("不认识的选项：%s（talk 只能加 --voice ID）" % a)
    out = list(args)
    ear = None
    if len(out) >= 2 and out[-1].strip().upper() in ("L", "R", "C"):
        ear = out.pop().strip().upper()
    if any(a.strip().upper() in ("L", "R", "C") for a in out):
        fail("耳朵（L、R 或 C）只能放在最后一个，前面是要说的话")
    out = [a for a in out if a.strip()]
    if not out:
        fail('用法：talk "一段话" ["下一段" ...] [L|R|C]')
    if len(out) > 4:
        fail("一次最多 4 段（这次 %d 段）。说完了再留。" % len(out))
    return out, ear


def step(cmd, rest):
    """(body for /cmd, confirmation) for one command that can also go in a chain."""
    rest, voice = pop_option(rest, "--voice")
    if voice and cmd not in ("say", "talk", "stop"):
        fail("--voice 只能用在 say、talk、stop 上")
    if cmd == "say":
        line, _, given = line_of(rest, flags=("--insert", "--breath", "--fresh"))
        if not line:
            fail('用法：say "一句话" [L|R|C] [--insert] [--fresh] [--breath] [--voice ID]')
        if "--fresh" in given and "--insert" not in given:
            fail("--fresh 要和 --insert 一起用")
        body = dict({"op": "say"}, **line)
        if voice:
            body["voice"] = voice
        if "--insert" in given:
            body["mode"] = "insert"
        if "--fresh" in given:
            body["fresh"] = True
        return body, "好，%s说。%s" % ("语音一好就" if "--insert" in given else "等前面的动作做完再", "之前留着没说的已经清掉。" if "--fresh" in given else "")
    if cmd == "bed":
        if not rest or rest[0].startswith("--"):
            fail('用法：bed <工具> [L|R] ["一句话"] [--breath]')
        line, side, _ = line_of(rest[1:])
        body = {"op": "bed", "tool": rest[0], "side": side or "keep"}
        if line:
            body["say"] = line
        return body, "好，这一下做完就换。"
    if cmd in ("side", "swap"):
        line, side, _ = line_of(rest)
        body = {"op": cmd}
        if side and cmd == "side":
            body["side"] = side
        if line:
            body["say"] = line
        return body, "好，这一下做完就换边。" if cmd == "side" else "好，这一下做完两个声音就换边，工具跟着走。"
    if cmd == "stop":
        line, _, _ = line_of(rest)
        if voice and not line:
            fail('--voice 是给这句话的：stop "一句话" L|R --voice ID')
        body = {"op": "stop"}
        if line:
            if voice:
                line["voice"] = voice
            body["say"] = line
        return body, "好，这一下做完就停%s。" % ("，然后说这句" if line else "")
    if cmd == "talk":
        parts, ear = talk_args(rest)
        body = {"op": "talk", "lines": parts}
        if ear:
            body["side"] = ear
        if voice:
            body["voice"] = voice
        return body, "好，这 %d 段会在这个动作做着的时候一段一段说；换动作时没说完的就不说了。" % len(parts)
    parse(rest, texts=0, sides=False)  # resume
    return {"op": "resume"}, "好，继续。"


def chain(argv):
    parts, cur = [], []
    for a in argv:
        if a.strip().lower() == "then":
            parts.append(cur)
            cur = []
        else:
            cur.append(a)
    parts.append(cur)
    steps = []
    for i, p in enumerate(parts):
        if not p:
            fail("then 前后要各有一步（第 %d 步是空的）" % (i + 1))
        if p[0] not in STEPS:
            fail("第 %d 步不能放进一串：%s（一串里只能用 %s）" % (i + 1, p[0], "、".join(STEPS)))
        steps.append(step(p[0], p[1:])[0])
    call("/cmd", {"op": "seq", "steps": steps})
    print("好，这 %d 步会一步接一步做完。" % len(steps))


def volume(s):
    t = s.get("trim_db") or 0.0
    lo, hi = s.get("trim_range") or (-15.0, 3.0)
    if abs(t) < 0.5:
        return "音效现在是默认音量。"
    out = "音效现在比默认%s %d dB" % ("小" if t < 0 else "大", round(abs(t)))
    if t <= lo + 0.5:
        return out + "，已经是最小了。"
    if t >= hi - 0.5:
        return out + "，已经是最大了。"
    return out + "。"


def show_tools(rest):
    _, _, given = parse(rest, flags=("--duo",), texts=0, sides=False)
    for t in call("/tools?duo=1" if "--duo" in given else "/tools"):
        print("%s  %s  %s%s%s%s" % (t["tool"], t.get("zh", t["tool"]), "/".join(SIDES.get(s, s) for s in t.get("sides", [])),
                                    "  " + t["feel"] if t.get("feel") else "", "  （试用）" if t.get("trial") else "",
                                    "  （双人场次才有）" if t.get("duo") else ""))


def show_status():
    s = call("/state")
    live = s["session"] != "off"
    print("状态：%s%s" % (SESSION.get(s["session"], s["session"]), "，听众在听" if s.get("listening") else "，听众没在听" if live else ""))
    pair = s.get("pair") if live else None
    if pair:
        lanes = pair.get("lanes") or {}
        for who, ear in sorted((pair.get("ears") or {}).items()):
            ln = lanes.get(who) or {}
            tool = ("%s（%g 分钟）" % (ln["tool"], ln.get("min") or 0)) if ln.get("tool") else "工具停着"
            print("双人场次：%s 在%s，%s%s" % (who, SIDES.get(ear, ear), tool, "（你）" if WHO and who == WHO else ""))
        plan = pair.get("plan") or {}
        print("换过 %d 次边；节奏 %s%s" % (pair.get("swaps", 0), pair.get("pace"),
                                     "；哄睡的场次，打算 %g 分钟左右" % plan["target_min"] if plan.get("mode") == "sleep" and plan.get("target_min") else ""))
    elif s.get("now_playing") and not s.get("paused"):
        np = s["now_playing"]
        print("正在放：%s %s（这个动作 %g 分钟）" % (np["tool"], SIDES.get(np["side"], np["side"]), s.get("action_min") or 0))
    elif s["session"] == "live":
        print("音效停着")
    if s.get("session_min") is not None:
        print("这一场开了 %g 分钟" % s["session_min"])
    if live and abs(s.get("trim_db") or 0) >= 0.5:
        print(volume(s))
    if s.get("speaking"):
        print("正在说话")
    if s.get("queue"):
        print("排着：%d 件" % len(s["queue"]))
    if s.get("talk"):
        heads = "、".join("「%s…」" % h for h in s.get("talk_heads") or [])
        print("还有 %d 段话等着慢慢说%s%s" % (s["talk"], "：" + heads if heads else "", "（先停着，release 后接着说）" if s.get("held") else ""))
    print("今天合成的语音：%d / %d 字" % (s.get("voice_today", 0), s.get("voice_cap", 0)))


def event_line(e):
    kind = e.get("event")
    head = "#%s %s %s" % (e.get("id"), e.get("at", ""), kind)
    if kind == "action_reminder":
        used = "、".join("%s %s %g 分钟" % (u["tool"], SIDES.get(u["side"], u["side"]), u["min"]) for u in e.get("used") or [])
        unused = "、".join(u["tool"] for u in e.get("unused") or []) or "无"
        talk = e.get("talk") or {}
        return "%s：%s %s 已经 %g 分钟（这一场 %g 分钟）。用过：%s；没用过：%s；上次以来 talk 说了 %d 段、没说完扔掉 %d 段；今天语音还剩 %s 字" % (
            head, e.get("tool") or "音效停着", SIDES.get(e.get("side"), e.get("side") or ""), e.get("action_min", 0), e.get("session_min", 0),
            used or "无", unused, talk.get("said", 0), talk.get("dropped", 0), e.get("voice_left"))
    if kind == "opened":
        return "%s：%s %s%s" % (head, e.get("tool"), SIDES.get(e.get("side"), e.get("side") or ""), "，开场时听众已经在听" if e.get("listener_present") else "")
    if kind == "listening":
        return head + "：听众开始听了"
    if kind == "closed":
        return "%s：这一场结束了（%s）" % (head, e.get("reason"))
    if kind == "winddown":
        return "%s：快到收尾的时候了（这一场 %g 分钟，打算 %g 分钟%s）" % (head, e.get("session_min", 0), e.get("target_min") or 0, "，听众像是睡着了" if e.get("asleep") else "")
    rest = {k: v for k, v in e.items() if k not in ("id", "at", "event", "epoch")}
    return "%s %s" % (head, json.dumps(rest, ensure_ascii=False)) if rest else head


def show_events(rest):
    rest, after = pop_option(rest, "--after")
    parse(rest, texts=0, sides=False)
    if after is not None and not after.isdigit():
        fail("--after 后面写事件编号（上次打印的“下次用 --after N”里的 N）")
    out = call("/events?after=%d" % (int(after) if after is not None else 0))
    evs = out.get("events") or []
    if after is None and len(evs) > 10:
        print("（只列最近 10 件，共 %d 件）" % len(evs))
        evs = evs[-10:]
    for e in evs:
        print(event_line(e))
    if not evs:
        print("没有新的事件。")
    print("下次用 --after %d" % out.get("next", 0))


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return
    if any(a.strip().lower() == "then" for a in argv):
        return chain(argv)
    cmd, rest = argv[0], argv[1:]
    if cmd == "tools":
        return show_tools(rest)
    if cmd == "status":
        parse(rest, texts=0, sides=False)
        return show_status()
    if cmd == "events":
        return show_events(rest)
    if cmd == "open":
        if not rest or rest[0].startswith("--"):
            fail('用法：open <工具> [L|R] ["开场白"] [--duo] [--sleep|--day]')
        line, side, given = line_of(rest[1:], flags=("--duo", "--sleep", "--day", "--breath"))
        if "--sleep" in given and "--day" in given:
            fail("--sleep 和 --day 只选一个")
        body = {"op": "open", "tool": rest[0]}
        if side:
            body["side"] = side
        if line:
            body["say"] = line
        if "--duo" in given:
            body["duo"] = True
        if given & {"--sleep", "--day"}:
            body["mode"] = "sleep" if "--sleep" in given else "day"
        out = call("/cmd", body)
        if out.get("ears"):
            ears = "，".join("%s 在%s" % (w, SIDES.get(s, s)) for w, s in sorted(out["ears"].items()))
            print("双人场次（%s）：%s。" % ("哄睡" if out.get("mode") == "sleep" else "白天", ears))
        if out.get("listening"):
            print("开好了。听众已经在听，开场白马上会说出来。")
        else:
            print("开好了。把这个链接发给听众：%s\n听众点开始听以后，开场白和音效才开始。" % out.get("link"))
        return
    if cmd in STEPS:
        body, msg = step(cmd, rest)
        out = call("/cmd", body)
        if isinstance(out, dict) and out.get("later"):
            msg = "好，这 %d 段等听众开始听、开场白说完，再一段一段说。" % len(out.get("ids") or [])
        if isinstance(out, dict) and out.get("note"):
            msg += out["note"]
        print(msg)
        return
    if cmd == "hold":
        texts, _, _ = parse(rest, sides=False)
        body = {"op": "hold"}
        if texts:
            try:
                body["s"] = float(texts[0])
            except ValueError:
                fail("hold 后面写秒数，比如 hold 60")
        out = call("/cmd", body)
        print("好，还没说的话先停着，说完你的回应再 release。" if out.get("done") else "现在没有在进行的场次，记下了一次互动。")
        return
    if cmd == "release":
        parse(rest, texts=0, sides=False)
        out = call("/cmd", {"op": "release"})
        print("好，留着的话接着说。" if out.get("done") else "现在没有在进行的场次。")
        return
    if cmd in ("quieter", "louder"):
        parse(rest, texts=0, sides=False)
        call("/cmd", {"op": "trim", "db": -3 if cmd == "quieter" else 3})
        print("好。" + volume(call("/state")))
        return
    if cmd == "end":
        line, _, _ = line_of(rest)
        body = {"op": "end"}
        if line:
            body["say"] = line
        out = call("/cmd", body)
        print("现在没有在进行的场次（听众还没开始听的那一场会直接关掉）。" if out.get("state") == "off" else "好，这一下做完就收尾。")
        return
    fail("不认识的命令：%s（python3 asmr.py --help 看命令）" % cmd)


if __name__ == "__main__":
    main(sys.argv[1:])
