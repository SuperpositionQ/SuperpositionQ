"""Draws assets/activity-dark.svg and assets/activity-light.svg from live GitHub data.

Standard library only. Runs daily from .github/workflows/activity.yml.
"""
import json
import os
import pathlib
import urllib.request
from collections import Counter
from xml.sax.saxutils import escape

ROOT = pathlib.Path(__file__).resolve().parent.parent
GLYPHS = json.loads((ROOT / "scripts/glyphs.json").read_text())
# Languages that say little about engineering skill; edit freely.
SKIP = {"HTML", "CSS", "Jupyter Notebook"}

THEMES = {
    "dark": dict(bg="#191329", ink="#F7F2FB", mut="#BDB2D0", wave="#FFC56B",
                 c=["#8FB4FF", "#F58FA3", "#6FD3B8", "#C6A2FF", "#8D82A3"]),
    "light": dict(bg="#EFEBF7", ink="#21183A", mut="#594E70", wave="#B06A00",
                  c=["#2F5FC4", "#BF3A58", "#14785F", "#7A45C9", "#8A7FA0"]),
}

QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    contributionsCollection { contributionCalendar {
      totalContributions
      weeks { contributionDays { contributionCount } }
    } }
    repositories(first: 100, after: $after, ownerAffiliations: OWNER,
                 isFork: false, privacy: PUBLIC) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { languages(first: 20) { edges { size node { name } } } }
    }
  }
}"""


def fetch(login, token):
    after, langs = None, Counter()
    while True:
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            json.dumps({"query": QUERY, "variables": {"login": login, "after": after}}).encode(),
            {"Authorization": f"bearer {token}", "User-Agent": login},
        )
        with urllib.request.urlopen(req, timeout=30) as res:
            body = json.load(res)
        if body.get("errors"):
            raise SystemExit(body["errors"])
        user = body["data"]["user"]
        repos = user["repositories"]
        for repo in repos["nodes"]:
            for edge in repo["languages"]["edges"]:
                if edge["node"]["name"] not in SKIP:
                    langs[edge["node"]["name"]] += edge["size"]
        if not repos["pageInfo"]["hasNextPage"]:
            break
        after = repos["pageInfo"]["endCursor"]
    cal = user["contributionsCollection"]["contributionCalendar"]
    weeks = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in cal["weeks"]]
    return cal["totalContributions"], repos["totalCount"], weeks, langs


def width(s, size, font="body"):
    return sum(GLYPHS[font].get(c, GLYPHS[font]["?"])[0] for c in s) * size / 1000


def text(s, x, y, size, fill, font="body"):
    out, pos = [], 0
    for c in s:
        adv, path = GLYPHS[font].get(c, GLYPHS[font]["?"])
        if path:
            out.append(f'<path transform="translate({pos})" d="{path}"/>')
        pos += adv
    return f'<g fill="{fill}" transform="translate({x:.1f} {y}) scale({size / 1000})">{"".join(out)}</g>'


def curve(weeks, x0, x1, base, height):
    peak = max(weeks) or 1
    step = (x1 - x0) / max(len(weeks) - 1, 1)
    pts = [(x0 + i * step, base - height * v / peak) for i, v in enumerate(weeks)]
    d = f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        mid = (ax + bx) / 2
        d += f"C{mid:.1f} {ay:.1f} {mid:.1f} {by:.1f} {bx:.1f} {by:.1f}"
    return d


def render(theme, data):
    t = THEMES[theme]
    total, repos, weeks, langs = data
    b = ""
    x = 48
    for value, label in ((f"{total:,}", "contributions, past year"), (f"{repos:,}", "public repositories")):
        b += text(value, x, 82, 50, t["ink"], "serif") + text(label, x, 110, 18, t["mut"])
        x += max(width(value, 50, "serif"), width(label, 18)) + 56
    if weeks:
        line = curve(weeks, 48, 812, 232, 90)
        b += f'<path d="{line}V240H48Z" fill="{t["wave"]}" opacity=".16"/>'
        b += f'<path d="{line}" fill="none" stroke="{t["wave"]}" stroke-width="3.5" stroke-linecap="round"/>'
        b += text("Contributions per week", 48, 268, 17, t["mut"])
    height = 296
    size = sum(langs.values())
    if size:
        top = langs.most_common(4)
        rest = size - sum(v for _, v in top)
        if rest / size >= 0.005:
            top.append(("Other", rest))
        room, x = 764 - 4 * (len(top) - 1), 48.0
        for i, (_, v) in enumerate(top):
            w = room * v / size
            b += f'<rect x="{x:.1f}" y="300" width="{max(w, 1):.1f}" height="14" rx="{min(7, w / 2):.1f}" fill="{t["c"][i]}"/>'
            x += w + 4
        x, y = 48, 348
        for i, (name, v) in enumerate(top):
            label = f"{name} {100 * v / size:.0f}%" if v / size >= 0.01 else f"{name} <1%"
            w = 19 + width(label, 17, "bold")
            if x + w > 812:
                x, y = 48, y + 28
            b += f'<circle cx="{x + 6}" cy="{y - 6}" r="6" fill="{t["c"][i]}"/>' + text(label, x + 19, y, 17, t["ink"], "bold")
            x += w + 26
        height = y + 30
    title = escape(f"{total:,} contributions in the past year across {repos} public repositories")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="860" height="{height}" viewBox="0 0 860 {height}" role="img">'
            f'<title>{title}</title><rect width="860" height="{height}" rx="22" fill="{t["bg"]}"/>{b}</svg>')


if __name__ == "__main__":
    data = fetch(os.environ["GITHUB_REPOSITORY_OWNER"], os.environ["GITHUB_TOKEN"])
    for name in THEMES:
        (ROOT / f"assets/activity-{name}.svg").write_text(render(name, data))
