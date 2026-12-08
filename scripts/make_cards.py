"""Generate profile stat cards as SVG files in assets/.

Needs GITHUB_TOKEN (the Actions token is enough) and GH_USER in the environment.
Uses only the standard library.
"""
import json
import os
import urllib.request
from datetime import date, timedelta
from html import escape

USER = os.environ.get("GH_USER", "Gailanimesh")
TOKEN = os.environ["GITHUB_TOKEN"]
OUT = os.path.join(os.path.dirname(__file__), "..", "assets")

BG, BORDER, TITLE, TEXT, ACCENT, MUTED = "#1a1b27", "#2a2d45", "#70a5fd", "#38bdae", "#bf91f3", "#a9b1d6"
FONT = "font-family:'Segoe UI',Ubuntu,'Helvetica Neue',Sans-Serif"

QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    name
    followers { totalCount }
    pullRequests { totalCount }
    issues { totalCount }
    contributionsCollection {
      totalCommitContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    repositories(first: 100, after: $cursor, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""


def gql(cursor=None):
    body = json.dumps({"query": QUERY, "variables": {"login": USER, "cursor": cursor}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        data = json.load(r)
    if "errors" in data:
        raise SystemExit(data["errors"])
    return data["data"]["user"]


def fetch():
    user = gql()
    repos = list(user["repositories"]["nodes"])
    page = user["repositories"]["pageInfo"]
    while page["hasNextPage"]:
        more = gql(page["endCursor"])["repositories"]
        repos += more["nodes"]
        page = more["pageInfo"]
    return user, repos


def fmt(n):
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def stats_card(user, repos):
    cc = user["contributionsCollection"]
    rows = [
        ("★", "Total stars", sum(r["stargazerCount"] for r in repos)),
        ("⬆", "Commits (last year)", cc["totalCommitContributions"]),
        ("⇅", "Pull requests", user["pullRequests"]["totalCount"]),
        ("!", "Issues", user["issues"]["totalCount"]),
        ("▦", "Public repos", user["repositories"]["totalCount"]),
        ("◉", "Contributions (last year)", cc["contributionCalendar"]["totalContributions"]),
    ]
    w, h = 440, 220
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="10" fill="{BG}" stroke="{BORDER}"/>',
        f'<text x="25" y="38" style="{FONT};font-size:18px;font-weight:600" fill="{TITLE}">'
        f'{escape(user["name"] or USER)}\'s GitHub stats</text>',
    ]
    for i, (icon, label, val) in enumerate(rows):
        y = 74 + i * 25
        out += [
            f'<text x="25" y="{y}" style="{FONT};font-size:14px" fill="{ACCENT}">{icon}</text>',
            f'<text x="48" y="{y}" style="{FONT};font-size:14px;font-weight:600" fill="{TEXT}">{label}:</text>',
            f'<text x="{w-30}" y="{y}" text-anchor="end" style="{FONT};font-size:14px;font-weight:700" fill="{MUTED}">{fmt(val)}</text>',
        ]
    out.append("</svg>")
    return "\n".join(out)


def langs_card(repos, top=8):
    sizes, colors = {}, {}
    for r in repos:
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            sizes[n] = sizes.get(n, 0) + e["size"]
            colors[n] = e["node"]["color"] or "#888"
    # Notebooks and markup swamp the real code, so leave them out.
    for skip in ("Jupyter Notebook", "HTML", "CSS"):
        sizes.pop(skip, None)
    items = sorted(sizes.items(), key=lambda kv: -kv[1])[:top]
    total = sum(v for _, v in items) or 1
    w, h = 340, 110 + ((len(items) + 1) // 2) * 24
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="10" fill="{BG}" stroke="{BORDER}"/>',
        f'<text x="25" y="38" style="{FONT};font-size:18px;font-weight:600" fill="{TITLE}">Most used languages</text>',
        f'<clipPath id="bar"><rect x="25" y="56" width="{w-50}" height="9" rx="4.5"/></clipPath>',
        '<g clip-path="url(#bar)">',
    ]
    x = 25.0
    for name, size in items:
        bw = (w - 50) * size / total
        out.append(f'<rect x="{x:.2f}" y="56" width="{bw + 0.5:.2f}" height="9" fill="{colors[name]}"/>')
        x += bw
    out.append("</g>")
    for i, (name, size) in enumerate(items):
        cx = 25 + (i % 2) * 150
        cy = 92 + (i // 2) * 24
        out += [
            f'<circle cx="{cx + 5}" cy="{cy - 4}" r="5" fill="{colors[name]}"/>',
            f'<text x="{cx + 16}" y="{cy}" style="{FONT};font-size:12px" fill="{MUTED}">'
            f'{escape(name)} <tspan fill="{TEXT}">{100 * size / total:.1f}%</tspan></text>',
        ]
    out.append("</svg>")
    return "\n".join(out)


def activity_card(user, days=31):
    cal = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    counts = {d["date"]: d["contributionCount"] for wk in cal for d in wk["contributionDays"]}
    today = date.today()
    series = [(today - timedelta(days=days - 1 - i)) for i in range(days)]
    vals = [counts.get(d.isoformat(), 0) for d in series]
    w, h, left, right, top, bottom = 900, 300, 50, 25, 55, 45
    pw, ph = w - left - right, h - top - bottom
    peak = max(max(vals), 1)
    step = max(1, -(-peak // 4))
    peak = step * 4
    pts = [(left + pw * i / (days - 1), top + ph * (1 - v / peak)) for i, v in enumerate(vals)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = f"{left},{top + ph} {line} {left + pw},{top + ph}"
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{ACCENT}" stop-opacity="0.45"/>'
        f'<stop offset="1" stop-color="{ACCENT}" stop-opacity="0"/></linearGradient></defs>',
        f'<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="10" fill="{BG}" stroke="{BORDER}"/>',
        f'<text x="{w/2}" y="34" text-anchor="middle" style="{FONT};font-size:18px;font-weight:600" fill="{TITLE}">'
        f'{escape(user["name"] or USER)}\'s contributions, last {days} days</text>',
    ]
    for k in range(5):
        y = top + ph * (1 - k / 4)
        out += [
            f'<line x1="{left}" y1="{y:.1f}" x2="{left + pw}" y2="{y:.1f}" stroke="{BORDER}"/>',
            f'<text x="{left - 10}" y="{y + 4:.1f}" text-anchor="end" style="{FONT};font-size:11px" fill="{MUTED}">{step * k}</text>',
        ]
    for i, d in enumerate(series):
        if i % 5 == 0 or i == days - 1:
            out.append(
                f'<text x="{pts[i][0]:.1f}" y="{top + ph + 20}" text-anchor="middle" style="{FONT};font-size:11px" fill="{MUTED}">'
                f'{d.strftime("%b %d")}</text>'
            )
    out += [
        f'<polygon points="{area}" fill="url(#fill)"/>',
        f'<polyline points="{line}" fill="none" stroke="{ACCENT}" stroke-width="2.5" stroke-linejoin="round"/>',
    ]
    out += [f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{TEXT}"/>' for x, y in pts]
    out.append("</svg>")
    return "\n".join(out)


def main():
    user, repos = fetch()
    os.makedirs(OUT, exist_ok=True)
    for name, svg in (
        ("stats.svg", stats_card(user, repos)),
        ("top-langs.svg", langs_card(repos)),
        ("activity.svg", activity_card(user)),
    ):
        with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(svg)
        print("wrote", name)
    # Data for a shields.io endpoint badge, so the README's repo count stays current.
    badge = {
        "schemaVersion": 1,
        "label": "repos",
        "message": str(user["repositories"]["totalCount"]),
        "color": "ff8906",
    }
    with open(os.path.join(OUT, "repos-badge.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(badge, f)
    print("wrote repos-badge.json")


if __name__ == "__main__":
    main()
