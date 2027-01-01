"""The layouts that have their own page in templates/layouts/: for each, what
Gemini is asked to write and how the answer is checked and trimmed to fit.

A layout here is picked up by cheatsheet_writer (prompt + cleaner) and by the
renderer (templates/layouts/<name>.html). Its steps share one shape:
{"caption", "say", "voice", "cue", plus the layout's own fields}.
"""

from __future__ import annotations

from typing import Any

ICONS = ("client", "browser", "phone", "user", "api", "server", "db", "cache", "queue", "cloud", "container")
ICON_ALIASES = {"client": "browser"}
SHAPES = ("box", "circle", "db", "cloud", "diamond", "text")
COUNTDOWN = 5.0  # seconds of the quiz ring
MIN_STEPS, MAX_STEPS = 7, 9  # steps in every 50 to 60 second Short

_HEAD = """You write a YouTube Short for "{{channel}}" ({{audience}}).
{intro}

Subject: {{subject}}
Topic: {{topic}}
Angle: {{angle}}
Language for captions and voice: {{lang_name}}

{fields}
- steps: {step_count}. Each step: caption (<= 30 characters, {{lang_name}}), say (what the
  narrator says, 2 short, complete sentences, 17 to 19 words (end each sentence properly; never drop words to hit the count), {{lang_name}}, plain spoken words, no
  symbols), cue (ONE word copied from that step's say, preferably an English tech term:
  the picture for the step appears when the narrator says it){step_fields}
- title_top: 1-3 words in English, the subject (e.g. {{title_top_ex}}); title_bottom: 1-3 words.
- cta: a short save prompt in {{lang_name}} (<= 45 characters), e.g. {{cta_ex}}.
- title: the YouTube title, <= 60 characters. Start with the exact English phrase a
  person types into YouTube search for this topic, then a short hook in {{lang_name}}.
  No clickbait the video doesn't deliver, no ALL CAPS words, at most one emoji.
- description: first line repeats the search phrase naturally in {{lang_name}} and says
  what the viewer learns; second line adds 2-3 related phrases people also search
  (English tech words); a blank line, then these hashtags only: {{hashtags}}
- tags: 6-10 search phrases: the main phrase, its common variants, the same in
  Hinglish word order, and "<topic> kaise kaam karta hai" when it fits.
- hook: first spoken line, <= 10 words, a question that makes a developer keep
  watching (e.g. {{hook_ex}}). Shown big on screen for the first two seconds.
- outro: <= 10 words, an A-or-B question about this topic with two short options a viewer can answer in one word in the comments (e.g. "UPI ya card, aap kya use karte ho?"); it is spoken at the end and asked again in the first comment
  (shown on the end banner; the video's spoken ending is added for you).
- Every statement and every line of code must be technically correct.

{{voice_rule}}{{owner_notes}}
Respond with ONLY a JSON object, no markdown fences:
{{{{"title": "...", "description": "...", "tags": ["6-10 tags"], "title_top": "...", "title_bottom": "...",
  "cta": "...", "hook": "...", "outro": "...", {example}}}}}
"""


def _prompt(*, intro: str, fields: str, step_count: str, step_fields: str, example: str) -> str:
    """A .format()-ready prompt. `example` is the layout's part of the JSON answer."""
    def esc(text: str) -> str:
        return text.replace("{", "{{").replace("}", "}}")

    return _HEAD.format(intro=esc(intro), fields=esc(fields), step_count=step_count, step_fields=esc(step_fields),
                        example=esc(example))


def _text(value: Any, limit: int) -> str:
    """One line, at most `limit` characters, cut only between words, so a label never
    shows half a word ("Azure Functio"). If the first words alone are too short, the last
    words are tried ("Azure Functions" in 13 -> "Functions"); one word that is too long
    ends in "…" so it reads as shortened, not misspelt."""
    s = " ".join(str(value or "").split())
    if len(s) <= limit:
        return s
    words = s.split()
    head = tail = ""
    for i in range(len(words), 0, -1):
        if len(" ".join(words[:i]).rstrip(" ,.;:-")) <= limit:
            head = " ".join(words[:i]).rstrip(" ,.;:-")
            break
    for i in range(len(words)):
        if len(" ".join(words[i:]).lstrip(" ,.;:-")) <= limit:
            tail = " ".join(words[i:]).lstrip(" ,.;:-")
            break
    if head and len(head) >= limit * 0.6:
        return head
    best = max(head, tail, key=len)
    return best if best else s[:max(1, limit - 1)].rstrip(" ,.;:-") + "…"


def _dicts(value: Any) -> list[dict]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _steps(spec: dict, extra=None) -> list[dict]:
    steps = []
    for raw in _dicts(spec.get("steps"))[:MAX_STEPS]:
        step = {"caption": _text(raw.get("caption"), 34), "say": str(raw.get("say") or ""),
                "voice": str(raw.get("voice") or ""), "cue": _text(raw.get("cue"), 30)}
        if not (step["say"] or step["caption"]):
            continue
        if extra:
            step.update(extra(raw))
        steps.append(step)
    if len(steps) < 3:
        raise ValueError("Gemini returned fewer than 3 usable steps")
    return steps


def _code(lines: Any, width: int, max_rows: int) -> tuple[list[str], dict[int, list[int]]]:
    """Wraps code to fit, and says which rows (1-based) each source line became."""
    from engine.cheatsheet_writer import _wrap_code

    source = [str(l) for l in lines] if isinstance(lines, list) else str(lines or "").splitlines()
    rows: list[str] = []
    where: dict[int, list[int]] = {}
    for i, line in enumerate(source, start=1):
        parts = _wrap_code(line, width) if line.strip() else [""]
        if len(rows) + len(parts) > max_rows:
            break
        where[i] = list(range(len(rows) + 1, len(rows) + len(parts) + 1))
        rows += parts
    return rows, where


def _phases(steps: list[dict], order: tuple[str, ...]) -> list[dict]:
    """Every phase present and in order; steps without a usable one take their turn."""
    given = [s.get("phase") for s in steps]
    ranks = [order.index(p) for p in given if p in order]
    if len(ranks) != len(steps) or ranks != sorted(ranks) or not set(order) <= set(given):
        n = len(steps)
        for i, s in enumerate(steps):
            s["phase"] = order[min(len(order) - 1, i)] if n <= len(order) else order[round(i * (len(order) - 1) / (n - 1))]
    return steps


def clean_whiteboard(spec: dict) -> dict:
    draw = spec.get("draw") if isinstance(spec.get("draw"), dict) else {}
    shapes, seen = [], set()
    for raw in _dicts(draw.get("shapes"))[:6]:
        sid, label = str(raw.get("id") or f"s{len(shapes) + 1}"), _text(raw.get("label"), 18)
        if label and sid not in seen:
            seen.add(sid)
            kind = str(raw.get("kind") or "box").lower()
            shapes.append({"id": sid, "kind": kind if kind in SHAPES else "box", "label": label,
                           "col": raw.get("col"), "row": raw.get("row")})
    steps = _steps(spec, lambda raw: {"show": [str(x) for x in raw.get("show") or [] if str(x) in seen]})
    if len(shapes) < 2:  # nothing to draw: one box per step's idea
        shapes = [{"id": f"s{i}", "kind": "box", "label": _text(s["caption"], 18), "col": 0, "row": i} for i, s in enumerate(steps[:4])]
        for i, s in enumerate(steps):
            s["show"] = [f"s{i}"] if i < len(shapes) else []
    ids = {s["id"] for s in shapes}
    arrows = [{"from": str(a.get("from")), "to": str(a.get("to")), "label": _text(a.get("label"), 6)}
              for a in _dicts(draw.get("arrows"))
              if str(a.get("from")) in ids and str(a.get("to")) in ids and str(a.get("from")) != str(a.get("to"))]
    spec["draw"], spec["steps"] = {"shapes": shapes, "arrows": arrows[:7]}, steps
    return spec


def clean_archmap(spec: dict) -> dict:
    nodes, seen = [], set()
    for raw in _dicts(spec.get("nodes"))[:6]:
        nid, label = str(raw.get("id") or f"n{len(nodes) + 1}"), _text(raw.get("label"), 14)
        if label and nid not in seen:
            seen.add(nid)
            icon = str(raw.get("icon") or "server").lower()
            icon = ICON_ALIASES.get(icon, icon)
            nodes.append({"id": nid, "icon": icon if icon in ICONS else "server", "label": label,
                          "col": raw.get("col"), "row": raw.get("row")})
    if len(nodes) < 3:
        raise ValueError("Gemini returned fewer than 3 architecture boxes")
    steps = _steps(spec, lambda raw: {"path": [str(x) for x in raw.get("path") or [] if str(x) in seen][:5],
                                      "fail": bool(raw.get("fail"))})
    if not any(s["path"] for s in steps):
        ids = [n["id"] for n in nodes]
        for i, s in enumerate(steps):
            s["path"] = ids[max(0, i):i + 2]
    links = [[str(a), str(b)] for a, b in (l for l in spec.get("links") or [] if isinstance(l, list) and len(l) == 2)
             if str(a) in seen and str(b) in seen]
    spec["nodes"], spec["links"], spec["steps"] = nodes, links[:8], steps
    return spec


def clean_bugfix(spec: dict) -> dict:
    bad, where = _code(spec.get("bad"), 32, 7)
    fixed, _ = _code(spec.get("fixed"), 32, 7)
    if not bad or not fixed or bad == fixed:
        raise ValueError("Gemini didn't return both the buggy and the fixed code")
    try:
        line = int(spec.get("bad_line"))
    except (TypeError, ValueError):
        line = 0
    output = spec.get("output") if isinstance(spec.get("output"), dict) else {}
    spec.pop("bad_line", None)
    spec.update(file=_text(spec.get("file") or "app.py", 28), bad=bad, fixed=fixed, bad_lines=where.get(line, []),
                error=_text(spec.get("error") or "Error", 32),
                output={"bad": _text(output.get("bad"), 70), "good": _text(output.get("good"), 70)},
                steps=_phases(_steps(spec, lambda raw: {"phase": str(raw.get("phase") or "")}), ("show", "error", "fix", "output")))
    return spec


def clean_beforeafter(spec: dict) -> dict:
    sides = {}
    for key, label, ms in (("before", "BEFORE", 800), ("after", "AFTER", 100)):
        raw = spec.get(key) if isinstance(spec.get(key), dict) else {}
        code, _ = _code(raw.get("code"), 26, 8)
        if not code:
            raise ValueError(f"Gemini returned no {key} code")
        try:
            value = round(float(raw.get("ms")))
        except (TypeError, ValueError):
            value = ms
        sides[key] = {"label": _text(raw.get("label") or label, 10), "code": code, "ms": value if value > 0 else ms}
    if sides["after"]["ms"] >= sides["before"]["ms"]:
        raise ValueError("the 'after' code must be faster than the 'before' code")
    spec.update(sides)
    spec["unit"] = _text(spec.get("unit") or "ms", 4)
    spec["note"] = _text(spec.get("note") or "illustrative numbers", 40)
    spec["steps"] = _phases(_steps(spec, lambda raw: {"phase": str(raw.get("phase") or "")}), ("before", "after", "race"))
    return spec


def clean_breakfix(spec: dict) -> dict:
    parts = []
    for raw in _dicts(spec.get("parts"))[:3]:
        label = _text(raw.get("label"), 16)
        if label:
            icon = str(raw.get("icon") or "server").lower()
            icon = ICON_ALIASES.get(icon, icon)
            parts.append({"icon": icon if icon in ICONS else "server", "label": label})
    if len(parts) < 3:
        raise ValueError("Gemini returned fewer than 3 parts")
    fix = spec.get("fix") if isinstance(spec.get("fix"), dict) else {}
    label = _text(fix.get("label"), 16)
    if not label:
        raise ValueError("Gemini returned no fix")
    icon = str(fix.get("icon") or "cache").lower()
    metric = spec.get("metric") if isinstance(spec.get("metric"), dict) else {}
    spec.update(parts=parts, broken=min(3, max(1, _number(spec.get("broken"), 3))), error=_text(spec.get("error") or "Error", 30),
                fix={"icon": icon if icon in ICONS else "cache", "label": label, "note": _text(fix.get("note") or label, 34)},
                metric={"label": _text(metric.get("label"), 16), "bad": _text(metric.get("bad"), 8), "good": _text(metric.get("good"), 8)},
                steps=_phases(_steps(spec, lambda raw: {"phase": str(raw.get("phase") or "")}), ("run", "break", "fix", "result")))
    return spec


def clean_countdown(spec: dict) -> dict:
    picks = []
    for raw in _dicts(spec.get("picks"))[:3]:
        name = _text(raw.get("name"), 24)
        if name:
            picks.append({"name": name, "why": _text(raw.get("why"), 60), "code": _text(raw.get("code"), 32)})
    if len(picks) < 3:
        raise ValueError("Gemini returned fewer than 3 picks")
    spec.update(picks=picks, steps=_phases(_steps(spec, lambda raw: {"phase": str(raw.get("phase") or "")}), ("three", "two", "one")))
    return spec


def clean_chat(spec: dict) -> dict:
    prompt, reply = _text(spec.get("prompt"), 90), _text(spec.get("reply"), 230)
    if not prompt or not reply:
        raise ValueError("Gemini returned no prompt or no reply")
    mark = " ".join(str(spec.get("highlight") or "").split())
    spec.update(prompt=prompt, reply=reply, highlight=mark if mark and mark in reply else "",
                app=_text(spec.get("app") or "AI Assistant", 24),
                steps=_phases(_steps(spec, lambda raw: {"phase": str(raw.get("phase") or "")}), ("prompt", "reply", "highlight")))
    return spec


def _number(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


def clean_quiz(spec: dict) -> dict:
    question = _text(spec.get("question"), 90)
    options = [_text(o, 34) for o in spec.get("options") or [] if str(o or "").strip()][:4] if isinstance(spec.get("options"), list) else []
    answer = _number(spec.get("answer"))
    # A quiz with a guessed answer would teach something wrong, so there is no fallback for it.
    if not question or len(options) != 4 or len(set(options)) != 4 or not 1 <= answer <= 4:
        raise ValueError("Gemini didn't return a question, four different options and the answer's number")
    steps = _phases(_steps(spec, lambda raw: {"phase": str(raw.get("phase") or ""),
                                              "cues": [_text(c, 30) for c in raw.get("cues") or []][:4]}),
                    ("ask", "think", "answer", "reason"))
    for step in steps:
        if step["phase"] == "think":
            step["hold"] = COUNTDOWN + 0.4  # the step lasts long enough for the whole countdown
    spec.update(question=question, options=options, answer=answer, reason=_text(spec.get("reason"), 80), steps=steps)
    return spec


def clean_mythfact(spec: dict) -> dict:
    cards = [{"myth": _text(c.get("myth"), 60), "fact": _text(c.get("fact"), 70)} for c in _dicts(spec.get("cards"))]
    cards = [c for c in cards if c["myth"] and c["fact"]][:4]
    if len(cards) < 3:
        raise ValueError("Gemini returned fewer than 3 myth and fact cards")
    steps = _steps(spec, lambda raw: {"card": _number(raw.get("card"))})
    named = [s["card"] for s in steps if s["card"]]
    # Every card in order; a card may take several steps in a row.
    if named != sorted(named) or set(named) != set(range(1, len(cards) + 1)):
        per = max(1, len(steps) // len(cards))
        for i, s in enumerate(steps):
            s["card"] = i // per + 1 if i // per < len(cards) else 0
    spec.update(cards=cards, steps=steps)
    return spec


def clean_timeline(spec: dict) -> dict:
    items = [{"label": _text(n.get("label"), 14), "date": _text(n.get("date"), 9), "note": _text(n.get("note"), 38)}
             for n in _dicts(spec.get("items"))]
    items = [n for n in items if n["label"]][:5]
    if len(items) < 3:
        raise ValueError("Gemini returned fewer than 3 timeline points")
    steps = _steps(spec, lambda raw: {"show": _number(raw.get("show"))})
    if not any(1 <= s["show"] <= len(items) for s in steps):
        for i, s in enumerate(steps):
            s["show"] = min(i + 1, len(items))
    spec.update(items=items, steps=steps)
    return spec


def clean_stats(spec: dict) -> dict:
    chart = spec.get("chart") if isinstance(spec.get("chart"), dict) else {}
    kind = "line" if str(chart.get("type") or "").lower() == "line" else "bar"
    points = []
    for raw in _dicts(chart.get("points")):
        try:
            value = float(raw.get("value"))
        except (TypeError, ValueError):
            continue
        label = _text(raw.get("label"), 7 if kind == "line" else 22)
        if label and 0 <= value < 1e12:
            points.append({"label": label, "value": int(value) if value.is_integer() else round(value, 2)})
    points = points[:6]
    if len(points) < 3 or not any(p["value"] for p in points):
        raise ValueError("Gemini returned fewer than 3 usable chart points")
    steps = _steps(spec, lambda raw: {"show": [n for n in map(_number, raw.get("show") or []) if 1 <= n <= len(points)]
                                      if isinstance(raw.get("show"), list) else []})
    if not any(s["show"] for s in steps):
        for i, s in enumerate(steps):
            s["show"] = [n + 1 for n in range(len(points)) if n * len(steps) // len(points) == i]
    # Gemini's figures can't be checked, so they are never shown as sourced data.
    spec.pop("source", None)
    spec.pop("real", None)
    spec.update(chart={"type": kind, "unit": _text(chart.get("unit"), 28), "points": points}, steps=steps)
    return spec


def clean_mindmap(spec: dict) -> dict:
    branches = []
    for raw in _dicts(spec.get("branches")):
        label = _text(raw.get("label"), 15)
        leaves = raw.get("leaves") if isinstance(raw.get("leaves"), list) else []
        if label:
            branches.append({"label": label, "leaves": [t for t in (_text(x, 17) for x in leaves) if t][:2]})
    branches = branches[:4]
    if len(branches) < 3:
        raise ValueError("Gemini returned fewer than 3 mind map branches")
    steps = _steps(spec, lambda raw: {"branch": _number(raw.get("branch"), -1)})
    if not all(0 <= s["branch"] <= len(branches) for s in steps) or not any(s["branch"] for s in steps):
        for i, s in enumerate(steps):
            s["branch"] = i + 1 if i < len(branches) else 0
    spec.update(center=_text(spec.get("center") or spec.get("title_top") or "Topic", 16), branches=branches, steps=steps)
    return spec


def clean_mobile(spec: dict) -> dict:
    screens = []
    for raw in _dicts(spec.get("screens")):
        items = [{"label": _text(x.get("label"), 18), "note": _text(x.get("note"), 22)} for x in _dicts(raw.get("items"))]
        screen = {"title": _text(raw.get("title"), 16), "items": [x for x in items if x["label"]][:3],
                  "button": _text(raw.get("button"), 16), "toast": _text(raw.get("toast"), 20)}
        if screen["title"] and (screen["items"] or screen["button"]):
            screens.append(screen)
    screens = screens[:4]
    if len(screens) < 2:
        raise ValueError("Gemini returned fewer than 2 usable app screens")

    def tap(value: Any) -> int:
        return -1 if str(value).strip().lower() == "button" else _number(value)

    steps = _steps(spec, lambda raw: {"screen": _number(raw.get("screen")), "tap": tap(raw.get("tap"))})
    if not all(1 <= s["screen"] <= len(screens) for s in steps) or len({s["screen"] for s in steps}) < 2:
        for i, s in enumerate(steps):
            s["screen"] = i * len(screens) // len(steps) + 1
    for step in steps:  # only things that are on that screen can be tapped
        screen = screens[step["screen"] - 1]
        if step["tap"] > len(screen["items"]) or step["tap"] < -1 or (step["tap"] == -1 and not screen["button"]):
            step["tap"] = 0
    spec.update(app=_text(spec.get("app") or spec.get("title_top") or "App", 16), screens=screens, steps=steps)
    return spec


def clean_devtools(spec: dict) -> dict:
    page = spec.get("page") if isinstance(spec.get("page"), dict) else {}
    requests = []
    for raw in _dicts(spec.get("requests")):
        name, status = _text(raw.get("name"), 24), _number(raw.get("status"))
        if name:
            requests.append({"name": name, "status": status if 100 <= status <= 599 else 0,
                             "ms": min(99999, max(0, _number(raw.get("ms"))))})
    logs = []
    for raw in _dicts(spec.get("logs")):
        text, level = _text(raw.get("text"), 60), str(raw.get("level") or "").lower()
        if text:
            logs.append({"level": {"warning": "warn"}.get(level, level) if level in ("error", "warn", "warning") else "log",
                         "text": text})
    requests, logs = requests[:5], logs[:4]
    if len(requests) + len(logs) < 2:
        raise ValueError("Gemini returned fewer than 2 DevTools rows")
    rows = {"network": len(requests), "console": len(logs)}

    def extra(raw: dict) -> dict:
        tab, state = str(raw.get("tab") or "").lower(), str(raw.get("page") or "").lower()
        return {"tab": tab if rows.get(tab) else "", "row": _number(raw.get("row")),
                "page": state if state in ("loading", "done", "error") else ""}

    steps = _steps(spec, extra)
    tab = "network" if requests else "console"
    for step in steps:
        tab = step["tab"] = step["tab"] or tab
        if not 0 <= step["row"] <= rows[tab]:
            step["row"] = 0
    if not any(s["row"] for s in steps):  # nothing named: walk through the rows
        every = [("network", i + 1) for i in range(len(requests))] + [("console", i + 1) for i in range(len(logs))]
        for i, s in enumerate(steps):
            s["tab"], s["row"] = every[i * len(every) // len(steps)]
    spec.update(url=_text(spec.get("url") or "localhost:5000", 34),
                page={"title": _text(page.get("title") or spec.get("title_top") or "My App", 22),
                      "text": _text(page.get("text"), 34), "button": _text(page.get("button"), 16),
                      "error": _text(page.get("error"), 34)},
                requests=requests, logs=logs, steps=steps)
    return spec


def clean_datatable(spec: dict) -> dict:
    tables = []
    for raw in _dicts(spec.get("tables"))[:2]:
        columns = [{"name": _text(c.get("name"), 12), "type": _text(c.get("type"), 9).upper(),
                    "key": str(c.get("key") or "").lower() if str(c.get("key") or "").lower() in ("pk", "fk") else ""}
                   for c in _dicts(raw.get("columns"))[:3]]
        if not columns or not all(c["name"] for c in columns):
            continue
        rows = []
        for row in raw.get("rows") or []:
            if isinstance(row, list) and len(row) >= len(columns):
                rows.append(["NULL" if v is None else _text(v, 11) for v in row[:len(columns)]])
        name = _text(raw.get("name"), 20)
        if name and rows:
            tables.append({"name": name, "columns": columns, "rows": rows})
    if not tables:
        raise ValueError("Gemini returned no table with columns and rows")
    for table in tables:
        table["rows"] = table["rows"][:3 if len(tables) == 2 else 6]
    names = {f"{t['name']}.{c['name']}".lower(): i for i, t in enumerate(tables) for c in t["columns"]}
    given = spec.get("join") if isinstance(spec.get("join"), dict) else {}
    join = {"from": str(given.get("from") or ""), "to": str(given.get("to") or "")}
    ends = [names.get(join[k].lower()) for k in ("from", "to")]
    if None in ends or ends[0] == ends[1]:
        join = None

    steps = _steps(spec, lambda raw: {"show": _number(raw.get("show")), "join": bool(raw.get("join")) and bool(join),
                                      "match": _text(raw.get("match"), 11),
                                      "column": str(raw.get("column") or "") if str(raw.get("column") or "").lower() in names else ""})
    for i in range(len(tables)):  # every table is brought in by some step
        if not any(s["show"] == i + 1 for s in steps):
            free = next((s for s in steps if not 1 <= s["show"] <= len(tables)), None)
            if free:
                free["show"] = i + 1
    if join and not any(s["join"] for s in steps):
        steps[-1]["join"] = True
    spec.pop("join", None)
    spec.update(tables=tables, steps=steps, **({"join": join} if join else {}))
    return spec


NOTE_LIMIT = 56  # the line at the bottom of the 3D layouts: two rows at most
DEVICES = ("laptop", "phone", "router", "firewall", "dns", "server", "database", "cloud")
SERVICES = ("web", "app", "function", "db", "storage", "queue", "cache", "gateway", "monitor", "identity", "ai", "cdn")


def clean_layers(spec: dict) -> dict:
    layers = [{"label": _text(n.get("label"), 18), "note": _text(n.get("note"), NOTE_LIMIT)} for n in _dicts(spec.get("layers"))]
    layers = [n for n in layers if n["label"]][:7]
    if len(layers) < 3:
        raise ValueError("Gemini returned fewer than 3 layers")
    steps = _steps(spec, lambda raw: {"layer": _number(raw.get("layer"), -1), "note": _text(raw.get("note"), NOTE_LIMIT)})
    if not all(0 <= s["layer"] <= len(layers) for s in steps) or not any(s["layer"] for s in steps):
        for i, s in enumerate(steps):
            s["layer"] = i + 1 if i < len(layers) else 0
    spec.update(layers=layers, steps=steps)
    return spec


def clean_packet(spec: dict) -> dict:
    hops = []
    for raw in _dicts(spec.get("hops")):
        label, kind = _text(raw.get("label"), 12), str(raw.get("kind") or "").lower()
        if label:
            hops.append({"label": label, "kind": kind if kind in DEVICES else "server", "note": _text(raw.get("note"), NOTE_LIMIT)})
    hops = hops[:6]
    if len(hops) < 3:
        raise ValueError("Gemini returned fewer than 3 network hops")
    steps = _steps(spec, lambda raw: {"hop": _number(raw.get("hop")), "drop": bool(raw.get("drop")),
                                      "note": _text(raw.get("note"), NOTE_LIMIT)})
    if not all(1 <= s["hop"] <= len(hops) for s in steps):
        for i, s in enumerate(steps):
            s["hop"] = 1 + round(i * (len(hops) - 1) / (len(steps) - 1))
    spec.update(packet=_text(spec.get("packet") or "request", 16), hops=hops, steps=steps)
    return spec


def clean_memory(spec: dict) -> dict:
    def op(raw: dict) -> dict | None:
        do = str(raw.get("do") or "").lower()
        out = {"do": do, "name": _text(raw.get("name"), 7)}
        if do in ("return", "gc"):
            return {"do": do}
        if do not in ("value", "new", "ref", "null") or not out["name"]:
            return None
        if do == "value":
            value = raw.get("value")
            out["value"] = _text("0" if value is None else value, 4)
        elif do == "new":
            out["type"] = _text(raw.get("type") or "Object", 8)
        elif do == "ref":
            out["from"] = _text(raw.get("from"), 7)
        return out

    steps = _steps(spec, lambda raw: {"ops": [o for o in map(op, _dicts(raw.get("ops"))) if o][:4],
                                      "note": _text(raw.get("note"), NOTE_LIMIT)})
    # Nothing in memory would ever be drawn, and inventing it could contradict the narration.
    if not any(o["do"] in ("value", "new") for s in steps for o in s["ops"]):
        raise ValueError("Gemini returned no variables or objects for the memory view")
    spec["steps"] = steps
    return spec


def clean_pods(spec: dict) -> dict:
    def extra(raw: dict) -> dict:
        action = str(raw.get("action") or "").lower()
        return {"action": action if action in ("deploy", "scale", "crash", "update", "traffic") else "",
                "replicas": min(6, max(0, _number(raw.get("replicas")))), "pod": min(6, max(0, _number(raw.get("pod")))),
                "version": _text(raw.get("version"), 4), "note": _text(raw.get("note"), NOTE_LIMIT)}

    steps = _steps(spec, extra)
    replicas = min(6, max(0, _number(spec.get("replicas"))))
    if not any(s["action"] for s in steps):
        for i, s in enumerate(steps):
            s["action"] = ("deploy", "traffic", "crash", "update")[min(i, 3)]
    if not replicas and not any(s["action"] in ("deploy", "scale") for s in steps):
        replicas = 3  # something has to be running for the steps to act on
    nodes = _number(spec.get("nodes"))
    spec.update(nodes=nodes if nodes in (2, 3) else 2, app=_text(spec.get("app") or "api", 12),
                version=_text(spec.get("version") or "v1", 4), replicas=replicas, steps=steps)
    return spec


def clean_datastruct(spec: dict) -> dict:
    kind = str(spec.get("structure") or "").lower()
    if kind not in ("array", "stack", "queue", "tree"):
        raise ValueError("Gemini didn't say which data structure to draw")

    def value(v: Any) -> str:
        text = _text("" if v is None else v, 4)
        if kind != "tree":
            return text
        return text if text.isdigit() and len(text) <= 3 else ""  # a tree compares numbers

    items = [v for v in map(value, spec.get("items") if isinstance(spec.get("items"), list) else []) if v]
    items = items[:7 if kind == "tree" else 5]

    def extra(raw: dict) -> dict:
        op = str(raw.get("op") or "").lower()
        op = {"push": "insert", "enqueue": "insert", "pop": "remove", "dequeue": "remove", "delete": "remove", "peek": "search"}.get(op, op)
        step = {"op": op if op in ("insert", "remove", "search") else "", "value": value(raw.get("value")),
                "cost": _text(raw.get("cost"), 8), "note": _text(raw.get("note"), NOTE_LIMIT)}
        if "index" in raw:
            step["index"] = max(0, _number(raw.get("index")))
        return step

    steps = _steps(spec, extra)
    if not any(s["op"] for s in steps):
        raise ValueError("Gemini returned no operation on the data structure")
    spec.update(structure=kind, items=items, steps=steps)
    return spec


def clean_cloudcity(spec: dict) -> dict:
    services, seen = [], set()
    for raw in _dicts(spec.get("services")):
        sid, label = str(raw.get("id") or f"s{len(services) + 1}"), _text(raw.get("label"), 13)
        if label and sid not in seen and len(services) < 6:
            seen.add(sid)
            kind = str(raw.get("kind") or "").lower()
            services.append({"id": sid, "label": label, "kind": kind if kind in SERVICES else "app",
                             "note": _text(raw.get("note"), NOTE_LIMIT)})
    if len(services) < 3:
        raise ValueError("Gemini returned fewer than 3 cloud services")
    steps = _steps(spec, lambda raw: {"path": [str(x) for x in raw.get("path") or [] if str(x) in seen][:4]
                                      if isinstance(raw.get("path"), list) else [],
                                      "note": _text(raw.get("note"), NOTE_LIMIT)})
    if not any(s["path"] for s in steps):
        ids = [s["id"] for s in services]
        for i, s in enumerate(steps):
            at = min(i, len(ids) - 1)
            s["path"] = ids[max(0, at - 1):at + 1]
    links = [[str(a), str(b)] for a, b in (l for l in spec.get("links") or [] if isinstance(l, list) and len(l) == 2)
             if str(a) in seen and str(b) in seen and str(a) != str(b)]
    spec.update(services=services, links=links[:8], steps=steps)
    return spec


# name: (prompt, title example, cleaner)
LAYOUTS: dict[str, tuple[str, str, Any]] = {
    "whiteboard": (_prompt(
        intro="""It explains ONE concept the way a good teacher does at a whiteboard: a simple diagram is
drawn stroke by stroke while the narrator explains. Best for "how X works".""",
        fields="""- draw.shapes: 3 to 6 shapes. Each: id, kind (box, circle, db for a database, cloud,
  diamond for a decision, text for a bare note), label (<= 16 characters), col (0 or 1,
  left or right) and row (0 to 3, top to bottom). Never two shapes in the same col and row.
  A straight top-to-bottom flow keeps every shape in col 0.
- draw.arrows: {from, to, label}, ids of shapes; label optional, <= 6 characters. Join
  neighbouring shapes.""",
        step_count="7 to 9, teaching the idea in order and ending on the takeaway",
        step_fields=", show (ids of the shapes this step draws, [] for a step that only explains; every shape drawn\n  exactly once).",
        example='"draw": {"shapes": [{"id": "a", "kind": "box", "label": "...", "col": 0, "row": 0}], '
                '"arrows": [{"from": "a", "to": "b", "label": ""}]},\n  "steps": [{"caption": "...", "say": "...", "cue": "...", "show": ["a"]}]',
    ), '"HOW 5G WORKS"', clean_whiteboard),
    "archmap": (_prompt(
        intro="""It shows an ARCHITECTURE: boxes (client, API, cache, database, queue) appear and connect,
and a request dot travels between them; a failing path flashes red.""",
        fields="""- nodes: 3 to 6 boxes. Each: id, icon (browser, phone, user, api, server, db, cache,
  queue, cloud or container), label (<= 12 characters, the real name: "UPI app",
  "Bank server", "Database"), col (0 or 1) and row (0 to 3). Never two in the same col and row.
  Put the client at the top and databases lower down.
- links: the connections, pairs of node ids, e.g. [["web","api"],["api","db"]].""",
        step_count="7 to 9: the normal request first, then what goes wrong or gets faster, then the takeaway",
        step_fields=""", path (2 to 4 node ids the request visits in this step, in order; every hop
  must be a link), fail (true only when the last hop of this path fails).""",
        example='"nodes": [{"id": "web", "icon": "browser", "label": "...", "col": 0, "row": 0}], "links": [["web", "api"]],\n'
                '  "steps": [{"caption": "...", "say": "...", "cue": "...", "path": ["web", "api"], "fail": false}]',
    ), '"UPI PAYMENT"', clean_archmap),
    "bugfix": (_prompt(
        intro="""It FIXES A BUG on screen: buggy code appears, the bad line turns red with the error, the
code changes into the fixed version which turns green, and an Output panel shows the result.""",
        fields="""- file: a realistic file name (e.g. "app.py").
- bad: the buggy snippet, 3 to 6 lines, each <= 32 characters, a real mistake people make when coding.
- bad_line: the 1-based number of the line in `bad` that is wrong.
- fixed: the corrected snippet, 3 to 7 lines, <= 32 characters, keeping unchanged lines
  exactly as they are in `bad`.
- error: the error or symptom, <= 28 characters (e.g. "TypeError").
- output.bad: what the Output panel prints with the bug (<= 60 characters); output.good:
  what it prints once fixed (<= 60 characters).""",
        step_count="8, two for each phase",
        step_fields=""", phase ("show" the code, then "error", then "fix", then "output", in that
  order; neighbouring steps share a phase and each adds something new).""",
        example='"file": "...", "bad": ["..."], "bad_line": 2, "fixed": ["..."], "error": "...", "output": {"bad": "...", "good": "..."},\n'
                '  "steps": [{"caption": "...", "say": "...", "cue": "...", "phase": "show"}]',
    ), '"BUG FIX"', clean_bugfix),
    "beforeafter": (_prompt(
        intro="""It compares SLOW code with FAST code: a split screen with a slider, the slow version on the
left and the fast one on the right, then their timing bars race.""",
        fields="""- before and after: label (<= 10 characters, e.g. "ONE BY ONE", "ALL AT ONCE"), code (3 to 7
  lines, each <= 26 characters: real code for a coding topic, otherwise the short steps of
  that way in plain words) and ms (a realistic time in milliseconds for the
  same work; after must be much smaller).
- note: "illustrative numbers" unless the topic itself gives measured numbers.""",
        step_count="7 or 8",
        step_fields=""", phase (two or three steps each: "before" for the slow code, then "after" for the fix, then "race"
  for the timing comparison, in that order).""",
        example='"before": {"label": "...", "code": ["..."], "ms": 900}, "after": {"label": "...", "code": ["..."], "ms": 60}, "note": "illustrative numbers",\n'
                '  "steps": [{"caption": "...", "say": "...", "cue": "...", "phase": "before"}]',
    ), '"FASTER SEARCH"', clean_beforeafter),
    "chat": (_prompt(
        intro="""It demonstrates an AI CHAT: a person's prompt types into a chat window, the assistant's
reply streams in, and its most useful part is highlighted. Best for prompting tips and how
LLMs behave. The assistant has no brand name.""",
        fields="""- prompt: what the user types, <= 80 characters, realistic.
- reply: the assistant's answer, <= 200 characters, plain text, correct and concrete.
- highlight: a short part of the reply (<= 40 characters), copied exactly, that matters most.""",
        step_count="7 or 8",
        step_fields=""", phase (two or three steps each, in this order: "prompt" for the question, then "reply" while it answers, then
  "highlight" for the key part).""",
        example='"prompt": "...", "reply": "...", "highlight": "...",\n  "steps": [{"caption": "...", "say": "...", "cue": "...", "phase": "prompt"}]',
    ), '"BETTER PROMPTS"', clean_chat),
    "breakfix": (_prompt(
        intro="""It is BREAK IT, FIX IT: requests flow through a small system, one part breaks and requests
pile up, then one fix drops in front of it and they flow again. Best for failures, bottlenecks
and patterns that solve them (cache, queue, retry, rate limit, index, load balancer).""",
        fields="""- parts: exactly 3, in the order a request meets them. Each: icon (browser, phone, user, api,
  server, db, cache, queue, cloud or container) and label (<= 16 characters).
- broken: the number (1 to 3) of the part that fails.
- error: what goes wrong, <= 30 characters.
- fix: icon (same list), label (<= 16 characters, e.g. "Redis cache") and note (what it does,
  <= 34 characters).
- metric: label (<= 16 characters, e.g. "Response time"), bad and good (<= 8 characters, a
  plainly illustrative example, e.g. "5 sec" and "80 ms").""",
        step_count="8, two for each phase",
        step_fields=""", phase ("run" while it works, then "break", then "fix", then "result", in that
  order; neighbouring steps share a phase and each adds something new).""",
        example='"parts": [{"icon": "browser", "label": "..."}], "broken": 3, "error": "...", "fix": {"icon": "cache", "label": "...", "note": "..."}, "metric": {"label": "...", "bad": "...", "good": "..."},\n'
                '  "steps": [{"caption": "...", "say": "...", "cue": "...", "phase": "run"}]',
    ), '"SLOW INTERNET"', clean_breakfix),
    "countdown": (_prompt(
        intro="""It is a TOP 3 COUNTDOWN: number 3 opens, then number 2, and number 1 stays locked until the
end. Best for tips, mistakes, commands and features.""",
        fields="""- picks: exactly 3, in rank order with number 1 (the best) FIRST. Each: name (<= 24
  characters), why (<= 60 characters) and code (one short real example, <= 32 characters).""",
        step_count="8: two for number 3, three for number 2, three for number 1",
        step_fields=""", phase ("three" presents picks[2], then "two" presents picks[1], then "one"
  presents picks[0], in that order). Do not name number 1 before the first "one" step, nor in
  the hook.""",
        example='"picks": [{"name": "...", "why": "...", "code": "..."}],\n'
                '  "steps": [{"caption": "...", "say": "...", "cue": "...", "phase": "three"}]',
    ), '"TOP 3 AI TOOLS"', clean_countdown),
    "quiz": (_prompt(
        intro="""It is a QUIZ: a question with four options, a five second countdown ring while the viewer
thinks, then the correct option glows with a one-line reason. Best for everyday
"which one is correct" questions.""",
        fields="""- question: <= 80 characters, with exactly one clearly correct option.
- options: exactly 4 different short answers, each <= 30 characters.
- answer: the number (1 to 4) of the correct option. Check it twice.
- reason: one line saying why it is correct, <= 70 characters.
- Nothing before the answer step may give the answer away.""",
        step_count="7 or 8",
        step_fields=""", phase (exactly one "ask", one "think", one "answer", then 4 or 5 "reason" steps
  that explain why, why each other option is wrong and where it matters in real life: "ask" reads the question and the options, then "think", then
  "answer", then "reason", in that order). The "ask" step also has cues: four words
  copied from its say, one per option in order, so each option appears as it is read
  (words that appear only once in that say).
  The "think" step's say is at most 6 words and the "ask" step's say may be 30 words.""",
        example='"question": "...", "options": ["...", "...", "...", "..."], "answer": 2, "reason": "...",\n'
                '  "steps": [{"caption": "...", "say": "...", "cue": "...", "phase": "ask", "cues": ["...", "...", "...", "..."]}]',
    ), '"UPI QUIZ"', clean_quiz),
    "mythfact": (_prompt(
        intro="""It busts MYTHS: cards showing a common belief flip over to show the fact.""",
        fields="""- cards: 3 or 4. Each: myth (something people really believe, <= 50 characters) and
  fact (the correction, <= 60 characters, precise and true).""",
        step_count="two per card in card order (7 to 9 in all, so add a closing step if needed)",
        step_fields=""", card (the card's number, from 1; 0 for a closing step). The first step of a card
  states the myth first and then the fact; cue is the first word of the fact part (the card
  flips there), a word not used earlier in that say. Its second step gives the reason or a
  real example.""",
        example='"cards": [{"myth": "...", "fact": "..."}],\n  "steps": [{"caption": "...", "say": "...", "cue": "...", "card": 1}]',
    ), '"BATTERY MYTHS"', clean_mythfact),
    "timeline": (_prompt(
        intro="""It tells a HISTORY on a timeline: version nodes appear one by one along a line.""",
        fields="""- items: 3 to 5 points, oldest first. Each: label (<= 12 characters, e.g. "UPI 2.0"), date
  (<= 8 characters, e.g. "Nov 2023") and note (the headline change, <= 34 characters).
  Only real releases with dates and features you are certain of.""",
        step_count="7 to 9, in item order, about two per item",
        step_fields=", show (the item's number, from 1; steps about the same item repeat it). cue is the version\n  or name in its say.",
        example='"items": [{"label": "...", "date": "...", "note": "..."}],\n  "steps": [{"caption": "...", "say": "...", "cue": "...", "show": 1}]',
    ), '"UPI HISTORY"', clean_timeline),
    "stats": (_prompt(
        intro="""It COMPARES NUMBERS with an animated chart: bars or a line grow while their values count up.
The screen labels them "illustrative numbers".""",
        fields="""- chart.type: "bar" (compare things) or "line" (how something grows).
- chart.unit: what the numbers are, <= 26 characters (e.g. "comparisons to find one").
- chart.points: 3 to 6, each {label, value}: label <= 18 characters for bars, <= 6 for a
  line; value a non-negative number.
- Use numbers that follow from how the thing works (operations, round trips, bytes) or a
  plainly made-up example. NEVER survey, market share, salary, popularity or benchmark
  figures, and never name a source. In say, present them as an example ("maan lo").""",
        step_count="7 or 8",
        step_fields=""", show (numbers, from 1, of the points this step reveals, [] for a step that only
  explains; every point exactly once).""",
        example='"chart": {"type": "bar", "unit": "...", "points": [{"label": "...", "value": 10}]},\n'
                '  "steps": [{"caption": "...", "say": "...", "cue": "...", "show": [1]}]',
    ), '"BIG O"', clean_stats),
    "mindmap": (_prompt(
        intro="""It is a MIND MAP: branches grow from the centre and the camera zooms to the branch being
explained. Best for an overview of one topic.""",
        fields="""- center: the topic, <= 14 characters.
- branches: 3 or 4. Each: label (<= 13 characters) and leaves (exactly 2, each <= 15
  characters).""",
        step_count="two per branch in order, then one last step with the takeaway",
        step_fields=", branch (the branch's number from 1; 0 for the last step, which shows the whole map).",
        example='"center": "...", "branches": [{"label": "...", "leaves": ["...", "..."]}],\n'
                '  "steps": [{"caption": "...", "say": "...", "cue": "...", "branch": 1}]',
    ), '"PHONE STORAGE"', clean_mindmap),
    "mobile": (_prompt(
        intro="""It shows a MOBILE APP on a phone: a finger taps, a ripple spreads and the next screen slides
in. Best for "what happens when you tap", app flows and mobile development ideas. Use an
unbranded, made-up app.""",
        fields="""- app: the app's name, <= 16 characters.
- screens: 2 to 4, in order. Each: title (<= 16 characters), items (0 to 3 rows, each
  {label <= 18 characters, note <= 22 characters}), button (<= 16 characters, or "") and
  toast (a short success banner that appears after the tap, <= 20 characters, or "").""",
        step_count="7 to 9, following the user's journey through the screens in order",
        step_fields=""", screen (the screen's number, from 1) and tap (what the finger taps in this
  step: an item's number from 1, "button", or 0 for nothing).""",
        example='"app": "...", "screens": [{"title": "...", "items": [{"label": "...", "note": "..."}], "button": "...", "toast": ""}],\n'
                '  "steps": [{"caption": "...", "say": "...", "cue": "...", "screen": 1, "tap": "button"}]',
    ), '"APP LOGIN FLOW"', clean_mobile),
    "devtools": (_prompt(
        intro="""It shows a BROWSER WITH DEVTOOLS: a web page on top and the Network or Console panel below,
lighting up the request or message being explained. Best for web debugging: HTTP status
codes, CORS, slow requests, JavaScript errors.""",
        fields="""- url: the page's address, <= 30 characters, a made-up or localhost address.
- page: title (<= 20 characters), text (one line of content, <= 30), button (<= 16 or "")
  and error (what the page shows when it fails, <= 30, or "").
- requests: 0 to 5 Network rows, each {name <= 22 characters like "/api/orders", status
  (a real HTTP status code, or 0 when the browser blocked it), ms}.
- logs: 0 to 4 Console rows, each {level: "log", "warn" or "error", text <= 56 characters,
  worded like the real browser or framework message}. At least 2 rows in all.""",
        step_count="7 to 9: what the user sees, what DevTools shows, the cause, the fix",
        step_fields=""", tab ("network" or "console"), row (number from 1 of the row explained in
  that tab, or 0) and page ("loading", "done" or "error").""",
        example='"url": "...", "page": {"title": "...", "text": "...", "button": "...", "error": "..."},\n'
                '  "requests": [{"name": "/api/orders", "status": 500, "ms": 120}], "logs": [{"level": "error", "text": "..."}],\n'
                '  "steps": [{"caption": "...", "say": "...", "cue": "...", "tab": "network", "row": 1, "page": "error"}]',
    ), '"CORS ERROR"', clean_devtools),
    "datatable": (_prompt(
        intro="""It teaches with DATABASE TABLES: SQL tables with typed columns fill with rows, and a line
joins the matching columns of two tables. Best for joins, keys and how SQL reads data.""",
        fields="""- tables: 1 or 2. Each: name (<= 16 characters), columns (2 or 3, each {name <= 12
  characters, type <= 9 characters such as INT or TEXT, key "pk", "fk" or ""}) and rows
  (3 rows, or up to 6 with one table; each a list of values in column order, each <= 11
  characters, made-up data).
- join: with two tables that relate, {"from": "table.column", "to": "table.column"};
  otherwise leave it out.""",
        step_count="7 to 9: meet each table, then the keys, then the join and the takeaway",
        step_fields=""", show (the number of the table this step brings in, from 1, else 0),
  column ("table.column" to highlight, or ""), join (true on the step where the join line
  is drawn and after) and match (the shared key value whose rows to light up, or "").""",
        example='"tables": [{"name": "users", "columns": [{"name": "id", "type": "INT", "key": "pk"}], "rows": [[1]]}],\n'
                '  "join": {"from": "orders.user_id", "to": "users.id"},\n'
                '  "steps": [{"caption": "...", "say": "...", "cue": "...", "show": 1, "column": "", "join": false, "match": ""}]',
    ), '"SQL JOIN"', clean_datatable),
    "layers": (_prompt(
        intro="""It shows a STACK OF LAYERS in 3D (OSI model, clean architecture, container image): the layer
being explained slides out of the stack and lights up.""",
        fields="""- layers: 3 to 7, TOP first. Each: label (<= 18 characters, e.g. "Transport") and note
  (what it does, <= 50 characters).""",
        step_count="7 to 9, going through the stack in order and ending on the takeaway",
        step_fields=", layer (the layer's number from 1 at the top; 0 for the whole stack).",
        example='"layers": [{"label": "...", "note": "..."}],\n  "steps": [{"caption": "...", "say": "...", "cue": "...", "layer": 1}]',
    ), '"OSI MODEL"', clean_layers),
    "packet": (_prompt(
        intro="""It follows a PACKET in 3D from hop to hop: laptop, router, DNS, firewall, server, database.
Best for "what happens when you hit a URL" and networking.""",
        fields="""- packet: what travels, <= 16 characters (e.g. "GET /orders").
- hops: 3 to 6, in order. Each: kind (laptop, phone, router, firewall, dns, server, database
  or cloud), label (<= 12 characters) and note (<= 50 characters).""",
        step_count="7 to 9, following the packet forward (several steps may stay on one hop)",
        step_fields=""", hop (number from 1 of the hop the packet reaches; 1 in the first step) and
  drop (true only if the packet is blocked there).""",
        example='"packet": "...", "hops": [{"kind": "laptop", "label": "...", "note": "..."}],\n  "steps": [{"caption": "...", "say": "...", "cue": "...", "hop": 1, "drop": false}]',
    ), '"DNS LOOKUP"', clean_packet),
    "memory": (_prompt(
        intro="""It shows MEMORY in 3D: variables pile up on the stack, objects appear on the heap, arrows
are the references and the garbage collector sweeps away objects nothing points to.""",
        fields="""- There is room for 5 stack variables and 4 heap objects at a time.""",
        step_count="7 to 9",
        step_fields=""", ops (the memory changes of this step, in order) and note (<= 50
  characters). An op is one of: {"do": "value", "name": "age", "value": "25"} for a value
  type on the stack; {"do": "new", "name": "user", "type": "User"} for an object on the heap
  with its reference; {"do": "ref", "name": "admin", "from": "user"} to copy a reference;
  {"do": "null", "name": "user"}; {"do": "return"} when the method ends and the stack is
  cleared; {"do": "gc"} when the collector runs. name <= 7, value <= 4, type <= 8 characters.
  The ops must be exactly what that step's say describes.""",
        example='"steps": [{"caption": "...", "say": "...", "cue": "...", "ops": [{"do": "new", "name": "user", "type": "User"}], "note": "..."}]',
    ), '"STACK vs HEAP"', clean_memory),
    "pods": (_prompt(
        intro="""It shows CONTAINERS ON KUBERNETES in 3D: pods land on nodes, a service sends them requests,
a crashed pod is replaced and a new version rolls out pod by pod.""",
        fields="""- nodes: 2 or 3. app: the app's name, <= 12 characters. version: "v1".
- replicas: pods already running at the start (0 to 6).""",
        step_count="7 to 9",
        step_fields=""", action ("deploy" or "scale" with replicas = the new total up to 6, "crash"
  with pod = its number, "update" with version = the new one, "traffic", or "") and note
  (<= 50 characters).""",
        example='"nodes": 2, "app": "orders", "version": "v1", "replicas": 0,\n  "steps": [{"caption": "...", "say": "...", "cue": "...", "action": "deploy", "replicas": 3, "note": "..."}]',
    ), '"KUBERNETES PODS"', clean_pods),
    "datastruct": (_prompt(
        intro="""It animates a DATA STRUCTURE in 3D: values are inserted, removed and searched one operation
at a time.""",
        fields="""- structure: "array", "stack", "queue" or "tree" (a binary search tree).
- items: the starting values, 2 to 4 of them, each <= 4 characters (whole numbers below
  1000 for a tree). An array, stack or queue never holds more than 6.""",
        step_count="7 to 9, one operation each (mix inserts, removes and searches so it never gets full)",
        step_fields=""", op ("insert", "remove", "search" or ""), value (inserted, deleted from a tree
  or searched for), index (arrays only, from 0), cost (that operation's cost, e.g. "O(1)") and
  note (<= 50 characters).""",
        example='"structure": "stack", "items": ["10", "20"],\n  "steps": [{"caption": "...", "say": "...", "cue": "...", "op": "insert", "value": "30", "cost": "O(1)", "note": "..."}]',
    ), '"STACK PUSH POP"', clean_datastruct),
    "cloudcity": (_prompt(
        intro="""It shows a CLOUD CITY in 3D: every cloud service is a building, and data
flows between them as lights on the roads. The city is only how it is drawn: never say the words building,
city or road to the viewer.""",
        fields="""- services: 3 to 6, in the order the data usually meets them. Each: id, label (<= 13
  characters, the service's real name, e.g. "Web Server", "Photo Storage"), kind (web, app,
  function, db, storage, queue, cache, gateway, monitor, identity, ai or cdn) and note (what
  it does, <= 50 characters).
- links: pairs of service ids that talk to each other.""",
        step_count="7 to 9, following the data through the system",
        step_fields=", path (1 to 3 service ids the data visits in this step, in order).",
        example='"services": [{"id": "web", "label": "...", "kind": "web", "note": "..."}], "links": [["web", "api"]],\n  "steps": [{"caption": "...", "say": "...", "cue": "...", "path": ["web", "api"]}]',
    ), '"CLOUD PHOTOS"', clean_cloudcity),
}

# The parts of a spec that only these layouts put on screen, so the safety and accuracy check reads them.
SCREEN_KEYS = ("draw", "nodes", "file", "bad", "fixed", "error", "output", "before", "after", "note", "prompt", "reply",
               "question", "options", "answer", "reason", "cards", "items", "chart", "center", "branches",
               "app", "screens", "url", "page", "requests", "logs", "tables", "join",
               "layers", "hops", "packet", "services", "structure",
               "parts", "broken", "fix", "metric", "picks")
