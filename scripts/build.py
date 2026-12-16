import datetime
import json
import os
import pathlib
import random
import re
import sys
import urllib.request
from html import escape

ROOT = pathlib.Path(__file__).resolve().parent.parent
P = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
W = 840
CYCLE = 24

THEMES = {
    "dark": {
        "text": "#f0f6fc", "muted": "#9198a1", "accent": "#ff4d4d", "line": "#30363d",
        "empty": "#1c1216", "scale": ["#4a1015", "#8c161d", "#cf222e", "#ff5a52"],
        "langs": ["#e5262f", "#e6e1dc", "#8c161d", "#8b8f96", "#ff9b94", "#4a4f57"],
        "face": ["#4a0f14", "#5f1218", "#74151c", "#8f1a21", "#ab2027", "#c9282e", "#e2373a", "#f5524e"],
    },
    "light": {
        "text": "#1f2328", "muted": "#59636e", "accent": "#c4161f", "line": "#d1d9e0",
        "empty": "#f6eceb", "scale": ["#f5b5b0", "#ea716c", "#cf222e", "#8c1119"],
        "langs": ["#cf222e", "#3d444d", "#f09a95", "#9aa2ab", "#7d1017", "#d1d5da"],
        "face": ["#5c0c12", "#7d1017", "#9b151d", "#b51c24", "#cb2a31", "#dc4a4c", "#ea716c", "#f39b95"],
    },
}

FONT = {
    "F": "11111 10000 10000 11110 10000 10000 10000",
    "U": "10001 10001 10001 10001 10001 10001 11111",
    "R": "11110 10001 10001 11110 10100 10010 10001",
    "K": "10001 10010 10100 11000 10100 10010 10001",
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "N": "10001 11001 11001 10101 10011 10011 10001",
    "D": "11110 10001 10001 10001 10001 10001 11110",
    "M": "10001 11011 10101 10101 10001 10001 10001",
}

QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount weekday } }
      }
    }
    repositories(first: 100, after: $after, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { languages(first: 30) { edges { size node { name } } } }
    }
  }
}
"""


def ask(after):
    body = json.dumps({"query": QUERY, "variables": {"login": P["login"], "after": after}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "User-Agent": P["login"]},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        out = json.load(res)
    if out.get("errors"):
        sys.exit("GitHub API error: " + json.dumps(out["errors"]))
    return out["data"]["user"]


def fetch():
    user = ask(None)
    col = user["contributionsCollection"]
    langs = {}
    repos = user["repositories"]
    while True:
        for node in repos["nodes"]:
            for edge in node["languages"]["edges"]:
                name = edge["node"]["name"]
                langs[name] = langs.get(name, 0) + edge["size"]
        if not repos["pageInfo"]["hasNextPage"]:
            break
        repos = ask(repos["pageInfo"]["endCursor"])["repositories"]
    cal = col["contributionCalendar"]
    days = [[d["date"], d["contributionCount"]] for w in cal["weeks"] for d in w["contributionDays"]]
    return {
        "total": cal["totalContributions"],
        "commits": col["totalCommitContributions"],
        "prs": col["totalPullRequestContributions"],
        "issues": col["totalIssueContributions"],
        "repos": user["repositories"]["totalCount"],
        "days": days,
        "langs": langs,
    }


def rect(x, y, s, fill, delay=None, r=1.5):
    cls = "" if delay is None else f' class="q" style="animation-delay:{delay:.2f}s"'
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{s:.1f}" height="{s:.1f}" rx="{r}" fill="{fill}"{cls}/>'


def text(x, y, value, fill, size=15, weight=400, anchor="start", delay=None):
    cls = "" if delay is None else f' class="t" style="animation-delay:{delay:.2f}s"'
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" fill="{fill}" font-size="{size}" font-weight="{weight}" '
        f'text-anchor="{anchor}"{cls}>{escape(value)}</text>'
    )


def svg(w, h, title, body):
    style = (
        "text{font-family:ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'Liberation Mono',monospace}"
        f".q{{animation:q {CYCLE}s linear infinite backwards}}"
        "@keyframes q{0%{opacity:0}1.5%,90%{opacity:1}92%,100%{opacity:0}}"
        f".n{{opacity:0;animation:n {CYCLE}s linear infinite backwards}}"
        "@keyframes n{0%{opacity:0}1%,3%{opacity:1}5%,100%{opacity:0}}"
        ".t{animation:t .5s ease-out backwards}"
        "@keyframes t{from{opacity:0}}"
        "@media (prefers-reduced-motion:reduce){.q,.n,.t{animation:none}}"
    )
    pad = 18 if w == W else 0
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h + pad}" viewBox="0 {-pad} {w} {h + pad}" '
        f'role="img" aria-label="{escape(title)}"><title>{escape(title)}</title>'
        f"<style>{style}</style>{''.join(body)}</svg>"
    )


def heading(c, name, command, y=20):
    out = [rect(0, y - 11, 11, c["accent"]), text(20, y, name, c["text"], 16, 700)]
    if command:
        out.append(text(20 + len(name) * 9.7 + 12, y, command, c["muted"], 14))
    return out


def icon(slug, x, y, s, c, prefix):
    raw = (ROOT / "assets" / "icons" / f"{slug}.svg").read_text(encoding="utf-8")
    box = re.search(r'viewBox="([^"]+)"', raw).group(1)
    inner = re.search(r"<svg[^>]*>(.*)</svg>", raw, re.S).group(1)
    inner = re.sub(r"<title>.*?</title>", "", inner, flags=re.S)
    inner = re.sub(r'\bid="', f'id="{prefix}', inner)
    inner = inner.replace("url(#", f"url(#{prefix}").replace('href="#', f'href="#{prefix}')
    fill = ""
    if slug in ("github", "linux", "unity", "mariadb", "instagram", "rust"):
        inner = re.sub(r'fill="(?!none)[^"]*"', "", inner)
        inner = re.sub(r'style="[^"]*"', "", inner)
        fill = f' fill="{c["accent"] if slug == "instagram" else c["text"]}"'
    return f'<svg x="{x}" y="{y}" width="{s}" height="{s}" viewBox="{box}"{fill}>{inner}</svg>'


def header(c):
    rnd = random.Random(7)
    out = []
    rows = (ROOT / "assets" / "portrait.txt").read_text().split()
    step = 5.8
    for y, row in enumerate(rows):
        for x, v in enumerate(row):
            if v != ".":
                delay = (len(rows) - y) * 0.03 + rnd.random() * 0.7
                out.append(rect(x * step, y * step, step - 0.9, c["face"][int(v)], round(delay, 1), 1))
    left, pitch = 322, 14
    lit = {}
    for line, word in enumerate(P["name"]):
        for i, ch in enumerate(word):
            for y, bits in enumerate(FONT[ch].split()):
                for x, b in enumerate(bits):
                    if b == "1":
                        lit[(i * 6 + x, line * 8 + y)] = True
    for y in range(15):
        for x in range(35):
            if rnd.random() < 0.6:
                color = rnd.choice(c["scale"])
                out.append(
                    f'<rect class="n" x="{left + x * pitch}" y="{14 + y * pitch}" width="12" height="12" '
                    f'rx="2" fill="{color}" style="animation-delay:{rnd.random() * 0.6:.1f}s"/>'
                )
    for x, y in lit:
        shade = c["accent"] if rnd.random() < 0.75 else c["scale"][2]
        out.append(rect(left + x * pitch, 14 + y * pitch, 12, shade, round(1 + x * 0.025 + rnd.random() * 0.3, 1), 2))
    out.append(text(left, 250, P["tagline"], c["text"], 15.5, 700, delay=1.4))
    out.append(rect(left, 263, 9, c["accent"]))
    out.append(text(left + 17, 272, P["location"], c["muted"], 14, delay=1.6))
    return svg(W, 280, " ".join(P["name"]) + ". " + P["tagline"], out)


def about(c):
    out = heading(c, "about", "git log --graph")
    items = P["about"]
    top, gap = 54, 32
    out.append(f'<path d="M8 {top - 5}V{top - 5 + gap * (len(items) - 1)}" stroke="{c["scale"][2]}" stroke-width="2"/>')
    for i, (sha, msg, when) in enumerate(items):
        y = top + i * gap
        d = 0.2 + i * 0.18
        out.append(rect(2, y - 11, 12, c["accent"], r=2))
        if i == 0:
            out.append(rect(5, y - 8, 6, c["empty"], r=1))
        out.append(text(32, y, sha, c["muted"], 15, delay=d))
        x = 108
        if i == 0:
            out.append(text(x, y, "(HEAD -> main)", c["accent"], 15, 700, delay=d))
            x += 136
        out.append(text(x, y, msg, c["text"], 15, 600, delay=d))
        out.append(text(W - 2, y, when, c["muted"], 13, anchor="end", delay=d))
    return svg(W, top + gap * (len(items) - 1) + 14, "About: recent work", out)


def stack(c):
    items = P["stack"]
    out = heading(c, "stack", f"ls ~/stack | wc -l  {len(items)}")
    cell = W / 8
    for i, (slug, name) in enumerate(items):
        x, y = (i % 8) * cell, 44 + (i // 8) * 88
        d = 0.2 + i * 0.07
        out.append(f'<g class="t" style="animation-delay:{d:.2f}s">')
        out.append(icon(slug, round(x + cell / 2 - 20, 1), y, 40, c, f"i{i}"))
        out.append(text(x + cell / 2, y + 62, name, c["text"], 13, anchor="middle"))
        out.append("</g>")
    return svg(W, 212, "Stack: " + ", ".join(n for _, n in items), out)


def stats(c, d):
    out = heading(c, "stats", "last 12 months")
    active = sum(1 for _, n in d["days"] if n)
    bars = [("commits", d["commits"]), ("PRs", d["prs"]), ("issues", d["issues"]), ("active days", active), ("repos", d["repos"])]
    peak = max(1, max(v for _, v in bars))
    base, blocks = 206, 14
    for i, (name, value) in enumerate(bars):
        x = i * 92
        count = max(1, round((value / peak) ** 0.5 * blocks)) if value else 0
        for b in range(count):
            color = c["scale"][3] if b == count - 1 else c["scale"][2]
            y = base - (b + 1) * 10
            out.append(
                f'<rect class="q" x="{x + 10}" y="{y}" width="58" height="8" rx="1.5" fill="{color}" '
                f'style="animation-delay:{i * 0.15 + b * 0.07:.2f}s"/>'
            )
        out.append(text(x + 39, base - count * 10 - 9, f"{value:,}", c["text"], 16, 700, "middle"))
        out.append(text(x + 39, base + 20, name, c["muted"], 13, anchor="middle"))

    left = 492
    out.append(rect(left, 9, 11, c["accent"]))
    out.append(text(left + 20, 20, "languages", c["text"], 16, 700))
    total = sum(d["langs"].values()) or 1
    ranked = sorted(d["langs"].items(), key=lambda kv: -kv[1])
    top = ranked[:5]
    rest = sum(v for _, v in ranked[5:])
    if rest:
        top.append(("Other", rest))
    cells = 100
    exact = [v / total * cells for _, v in top]
    share = [int(v) for v in exact]
    for i in sorted(range(len(top)), key=lambda i: share[i] - exact[i])[: cells - sum(share)]:
        share[i] += 1
    order = [i for i, n in enumerate(share) for _ in range(n)]
    for n, i in enumerate(order):
        x, y = n % 10, n // 10
        out.append(rect(left + x * 15.5, 54 + y * 15.5, 13.5, c["langs"][i], 0.3 + (x + y) * 0.06, 2))
    for i, (name, value) in enumerate(top):
        y = 68 + i * 26
        out.append(rect(left + 174, y - 10, 10, c["langs"][i], r=2))
        out.append(text(left + 192, y, name, c["text"], 14))
        out.append(text(W - 2, y, f"{value / total * 100:.1f}%", c["muted"], 14, anchor="end"))
    return svg(W, 234, f"Stats: {d['commits']} commits, {d['prs']} pull requests, {d['issues']} issues", out)


def spans(days):
    runs, start, last = [], None, None
    for date, n in days:
        if n:
            start = start or date
            last = date
        elif start:
            runs.append((start, last))
            start = None
    if start:
        runs.append((start, last))
    return runs


def length(run):
    a, b = (datetime.date.fromisoformat(v) for v in run)
    return (b - a).days + 1


def streak(c, d):
    out = heading(c, "streak", "git shortlog --since=1.year")
    days = d["days"]
    first = datetime.date.fromisoformat(days[0][0])
    offset = first.isoweekday() % 7
    peak = sorted(n for _, n in days if n)
    marks = [peak[int(len(peak) * q)] for q in (0.25, 0.5, 0.75)] if peak else [1, 2, 3]
    left, top, pitch = 36, 62, 12.2
    month = None
    for label, row in (("Mon", 1), ("Wed", 3), ("Fri", 5)):
        out.append(text(0, top + row * pitch + 9, label, c["muted"], 11))
    for i, (date, n) in enumerate(days):
        col, row = divmod(i + offset, 7)
        day = datetime.date.fromisoformat(date)
        x, y = left + col * pitch, top + row * pitch
        out.append(rect(x, y, 10.4, c["empty"], r=2))
        if n:
            level = sum(n >= m for m in marks)
            out.append(rect(x, y, 10.4, c["scale"][level], round(0.2 + col * 0.035 + row * 0.03, 2), 2))
        if day.day <= 7 and day.month != month and col < 52:
            month = day.month
            out.append(text(x, top - 9, day.strftime("%b"), c["muted"], 11))
    runs = spans(days)
    best = max(runs, key=length) if runs else None
    x = 706
    facts = [(f"{d['total']:,}", "contributions"), (plural(length(best) if best else 0), "longest streak"), (str(max(n for _, n in days)), "best day")]
    for i, (big, small) in enumerate(facts):
        y = 58 + i * 40
        out.append(text(x, y, big, c["accent"] if i == 0 else c["text"], 17, 700))
        out.append(text(x, y + 15, small, c["muted"], 12))
    return svg(W, 158, f"{d['total']} contributions in the last year", out)


def plural(n):
    return f"{n} day" if n == 1 else f"{n} days"


def project(c, p, i):
    w, h = 410, 132
    rnd = random.Random(p["slug"])
    out = [f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="6" fill="none" stroke="{c["line"]}"/>']
    out.append(rect(16, 19, 11, c["accent"], r=2))
    out.append(text(36, 30, p["name"], c["accent"], 17, 700))
    out.append(text(36 + len(p["name"]) * 10.3 + 10, 30, p["kind"], c["muted"], 12))
    for k in range(5):
        for r in range(2):
            out.append(rect(w - 62 + k * 9.5, 17 + r * 9.5, 8, rnd.choice(c["scale"]), 0.2 + i * 0.1 + rnd.random(), 1.5))
    for n, line in enumerate(p["text"]):
        out.append(text(16, 59 + n * 20, line, c["text"], 13.5))
    x = 16
    for n, tag in enumerate(p["tags"]):
        if n == 0:
            out.append(rect(x, 104, 10, c["accent"], r=5))
            x += 17
        out.append(text(x, 113, tag, c["text"] if n == 0 else c["muted"], 13, 700 if n == 0 else 400))
        x += len(tag) * 7.9 + 16
    return svg(w, h, f"{p['name']}: {' '.join(p['text'])}", out)


def link(c, slug, label, art):
    w = 150
    size = len(label) * 9.1 + 28
    x = (w - size) / 2
    out = []
    if art:
        out.append(icon(art, x, 8, 19, c, "l"))
    elif slug == "email":
        out.append(f'<path d="M{x + 1} 10h18v14h-18zM{x + 1} 11l9 7l9 -7" fill="none" stroke="{c["accent"]}" stroke-width="2"/>')
    else:
        for k, (a, b) in enumerate([(0, 0), (1, 0), (0, 1), (1, 1)]):
            out.append(rect(x + a * 10, 9 + b * 10, 8, c["scale"][3 - k % 2], r=1.5))
    out.append(text(x + 28, 23, label, c["text"], 15, 700))
    for k in range(int(len(label) * 9.1 // 7)):
        out.append(rect(x + 28 + k * 7, 30, 5, c["scale"][2], 0.1 + k * 0.07, 1))
    return svg(w, 42, label, out)


def footer(c, d):
    out = [text(0, 20, "$", c["accent"], 16, 700), text(18, 20, "git push origin main", c["text"], 16, 700)]
    out.append(text(0, 44, f"Writing objects: 100% ({d['total']:,}/{d['total']:,}), done.", c["muted"], 14))
    n = 60
    for i in range(n):
        out.append(rect(i * 14, 58, 12, c["scale"][min(3, 1 + i * 3 // n)], 0.2 + i * 0.05, 2))
    return svg(W, 74, "git push origin main, done", out)


def main():
    dest = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "dist")
    dest.mkdir(parents=True, exist_ok=True)
    source = os.environ.get("PROFILE_DATA")
    data = json.loads(pathlib.Path(source).read_text()) if source else fetch()
    for theme, c in THEMES.items():
        cards = {
            "header": header(c),
            "about": about(c),
            "stack": stack(c),
            "stats": stats(c, data),
            "streak": streak(c, data),
            "projects": svg(W, 28, "Projects", heading(c, "projects", "gh repo list --pinned")),
            "footer": footer(c, data),
        }
        for i, p in enumerate(P["projects"]):
            cards["project-" + p["slug"]] = project(c, p, i)
        for slug, label, art in P["links"]:
            cards["link-" + slug] = link(c, slug, label, art)
        for name, body in cards.items():
            (dest / f"{name}-{theme}.svg").write_text(body, encoding="utf-8")
    print(f"{len(list(dest.glob('*.svg')))} cards written to {dest}")


if __name__ == "__main__":
    main()
