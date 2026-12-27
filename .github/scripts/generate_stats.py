#!/usr/bin/env python3
"""Generate GitHub profile stats and top-languages SVGs using GitHub GraphQL API.

Zero external dependencies (Python stdlib only). Outputs light and dark variants
with transparent backgrounds to match the profile README palette.
"""

from __future__ import annotations

import html
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

GRAPHQL_URL = "https://api.github.com/graphql"

# Harmonized muted palette matching the profile README theme
PALETTE = [
    "#8CA9C5",  # slate blue
    "#9B91B9",  # dusty lavender
    "#A3B18A",  # sage green
    "#B5A18B",  # warm taupe
    "#6384A6",  # deep slate blue
    "#94A3B8",  # cool gray
]

THEMES = {
    "light": {
        "title": "#8CA9C5",
        "icon": "#9B91B9",
        "text": "#475569",
        "muted": "#64748B",
        "value": "#334155",
        "track": "#E2E8F0",
        "border": "#CBD5E1",
    },
    "dark": {
        "title": "#8CA9C5",
        "icon": "#9B91B9",
        "text": "#CBD5E1",
        "muted": "#94A3B8",
        "value": "#E2E8F0",
        "track": "#1E293B",
        "border": "#334155",
    },
}

USER_QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    name
    login
    followers {
      totalCount
    }
    pullRequests {
      totalCount
    }
    issues {
      totalCount
    }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
    }
    repositories(
      first: 100
      after: $after
      ownerAffiliations: OWNER
      isFork: false
      privacy: PUBLIC
      orderBy: { field: STARGAZERS, direction: DESC }
    ) {
      totalCount
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        stargazerCount
        languages(first: 10, orderBy: { field: SIZE, direction: DESC }) {
          edges {
            size
            node {
              name
            }
          }
        }
      }
    }
  }
}
"""

ICONS = {
    "star": (
        '<path d="M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 '
        '.416 1.279l-3.046 2.97.719 4.192a.75.75 0 0 1-1.088.791L8 12.347l-3.766 '
        '1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 '
        '.416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z"/>'
    ),
    "commit": (
        '<path d="M11.93 8.5a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 '
        '0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 '
        '1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z"/>'
    ),
    "pr": (
        '<path d="M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 '
        '0V5.372A2.25 2.25 0 0 1 1.5 3.25Zm5.677-.177L9.573.677A.25.25 0 0 1 10 '
        '.854V2.5h1A2.5 2.5 0 0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5a1 1 0 '
        '0 0-1-1h-1v1.646a.25.25 0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 '
        '0-.354ZM3.75 2.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm0 '
        '9.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm8.25.75a.75.75 0 1 0 '
        '1.5 0 .75.75 0 0 0-1.5 0Z"/>'
    ),
    "issue": (
        '<path d="M8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3Z"/>'
        '<path d="M8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0ZM1.5 8a6.5 6.5 0 1 0 13 '
        '0 6.5 6.5 0 0 0-13 0Z"/>'
    ),
    "repo": (
        '<path d="M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 '
        '0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 '
        '1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 '
        '0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8ZM5 12.25a.25.25 0 0 1 '
        '.25-.25h3.5a.25.25 0 0 1 .25.25v3.25a.25.25 0 0 1-.4.2l-1.45-1.087a.249.249 '
        '0 0 0-.3 0L5.4 15.7a.25.25 0 0 1-.4-.2Z"/>'
    ),
}


def graphql_request(token: str, query: str, variables: dict) -> dict:
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "twobirdsfly-profile-stats",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL HTTP {exc.code}: {body}") from exc

    if data.get("errors"):
        raise RuntimeError(f"GitHub GraphQL errors: {data['errors']}")
    return data["data"]


def fetch_stats(token: str, login: str) -> dict:
    after = None
    total_stars = 0
    total_repos = 0
    lang_sizes: dict[str, int] = {}
    summary: dict = {}

    while True:
        data = graphql_request(token, USER_QUERY, {"login": login, "after": after})
        user = data["user"]
        if not user:
            raise RuntimeError(f"User not found: {login}")

        if not summary:
            contrib = user["contributionsCollection"]
            summary = {
                "login": user["login"],
                "name": user.get("name") or user["login"],
                "commits": (
                    contrib["totalCommitContributions"]
                    + contrib.get("restrictedContributionsCount", 0)
                ),
                "prs": user["pullRequests"]["totalCount"],
                "issues": user["issues"]["totalCount"],
                "followers": user["followers"]["totalCount"],
            }

        repos = user["repositories"]
        total_repos = repos["totalCount"]
        for repo in repos["nodes"]:
            total_stars += repo["stargazerCount"]
            for edge in repo["languages"]["edges"]:
                name = edge["node"]["name"]
                lang_sizes[name] = lang_sizes.get(name, 0) + edge["size"]

        page_info = repos["pageInfo"]
        if not page_info["hasNextPage"]:
            break
        after = page_info["endCursor"]

    summary["stars"] = total_stars
    summary["repos"] = total_repos
    summary["languages"] = sorted(
        lang_sizes.items(), key=lambda kv: kv[1], reverse=True
    )
    return summary


def fmt_num(n: int) -> str:
    if n >= 1000:
        return f"{n / 1000:.1f}k"
    return str(n)


def render_stats_svg(stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    title = html.escape(f"{stats['login']}'s GitHub Stats")
    rows = [
        ("star", "Total Stars", fmt_num(stats["stars"])),
        ("commit", "Commits (1y)", fmt_num(stats["commits"])),
        ("pr", "Total PRs", fmt_num(stats["prs"])),
        ("issue", "Total Issues", fmt_num(stats["issues"])),
        ("repo", "Public Repos", fmt_num(stats["repos"])),
    ]

    row_parts = []
    start_y = 54
    step_y = 24
    for i, (icon_key, label, value) in enumerate(rows):
        y = start_y + i * step_y
        row_parts.append(
            f'<g transform="translate(20, {y})">'
            f'<svg x="0" y="-12" width="15" height="15" viewBox="0 0 16 16" fill="{t["icon"]}">'
            f'{ICONS[icon_key]}</svg>'
            f'<text x="24" y="0" class="label" fill="{t["text"]}">{html.escape(label)}</text>'
            f'<text x="220" y="0" class="value" fill="{t["value"]}" text-anchor="end">{html.escape(value)}</text>'
            f"</g>"
        )

    # Subtle accent ring on the right showing commit activity balance
    ring_cx, ring_cy, ring_r = 308, 96, 36
    circ = 2 * 3.14159265 * ring_r
    score = min(
        1.0,
        (stats["commits"] * 0.6 + stats["prs"] * 4 + stats["stars"] * 2 + stats["repos"] * 3)
        / 600.0,
    )
    score = max(0.18, score)
    dash = circ * score

    return f"""<svg width="380" height="170" viewBox="0 0 380 170" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{title}">
  <style>
    .title {{ font: 600 15px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }}
    .label {{ font: 500 12.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }}
    .value {{ font: 700 12.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }}
    .ring-num {{ font: 700 17px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }}
    .ring-sub {{ font: 500 10px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }}
  </style>
  <rect x="0.5" y="0.5" width="379" height="169" rx="10" fill="none" stroke="{t["border"]}" stroke-opacity="0.35"/>
  <text x="20" y="28" class="title" fill="{t["title"]}">{title}</text>
  {"".join(row_parts)}
  <g>
    <circle cx="{ring_cx}" cy="{ring_cy}" r="{ring_r}" stroke="{t["track"]}" stroke-width="6" fill="none"/>
    <circle cx="{ring_cx}" cy="{ring_cy}" r="{ring_r}" stroke="url(#grad-{theme_name})" stroke-width="6" stroke-linecap="round"
            stroke-dasharray="{dash:.1f} {circ:.1f}" transform="rotate(-90 {ring_cx} {ring_cy})" fill="none"/>
    <text x="{ring_cx}" y="{ring_cy + 2}" class="ring-num" fill="{t["title"]}" text-anchor="middle">{fmt_num(stats["commits"])}</text>
    <text x="{ring_cx}" y="{ring_cy + 16}" class="ring-sub" fill="{t["muted"]}" text-anchor="middle">commits</text>
  </g>
  <defs>
    <linearGradient id="grad-{theme_name}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#8CA9C5"/>
      <stop offset="100%" stop-color="#9B91B9"/>
    </linearGradient>
  </defs>
</svg>
"""


def render_langs_svg(stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    langs = stats["languages"][:6]
    total_size = sum(size for _, size in langs) or 1

    bar_x, bar_y, bar_w, bar_h = 20, 48, 280, 10
    clip_id = f"bar-clip-{theme_name}"

    bar_parts = []
    cur_x = float(bar_x)
    for i, (_, size) in enumerate(langs):
        seg_w = (size / total_size) * bar_w
        color = PALETTE[i % len(PALETTE)]
        bar_parts.append(
            f'<rect x="{cur_x:.2f}" y="{bar_y}" width="{seg_w + 0.5:.2f}" height="{bar_h}" fill="{color}"/>'
        )
        cur_x += seg_w

    if not bar_parts:
        bar_parts.append(
            f'<rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" fill="{t["track"]}"/>'
        )

    legend_parts = []
    col_x = [20, 168]
    for i, (name, size) in enumerate(langs):
        col = i % 2
        row = i // 2
        x = col_x[col]
        y = 84 + row * 28
        pct = (size / total_size) * 100
        color = PALETTE[i % len(PALETTE)]
        legend_parts.append(
            f'<g transform="translate({x}, {y})">'
            f'<circle cx="4" cy="-4" r="4.5" fill="{color}"/>'
            f'<text x="14" y="0" class="lang" fill="{t["text"]}">{html.escape(name)}</text>'
            f'<text x="132" y="0" class="pct" fill="{t["muted"]}" text-anchor="end">{pct:.1f}%</text>'
            f"</g>"
        )

    if not legend_parts:
        legend_parts.append(
            f'<text x="20" y="96" class="lang" fill="{t["muted"]}">No public language data yet</text>'
        )

    return f"""<svg width="320" height="170" viewBox="0 0 320 170" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Most Used Languages">
  <style>
    .title {{ font: 600 15px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }}
    .lang {{ font: 500 12px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }}
    .pct {{ font: 500 11.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }}
  </style>
  <defs>
    <clipPath id="{clip_id}">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5"/>
    </clipPath>
  </defs>
  <rect x="0.5" y="0.5" width="319" height="169" rx="10" fill="none" stroke="{t["border"]}" stroke-opacity="0.35"/>
  <text x="20" y="28" class="title" fill="{t["title"]}">Most Used Languages</text>
  <g clip-path="url(#{clip_id})">
    {"".join(bar_parts)}
  </g>
  {"".join(legend_parts)}
</svg>
"""


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("Error: GITHUB_TOKEN environment variable is required.", file=sys.stderr)
        return 1

    login = os.environ.get("GITHUB_REPOSITORY_OWNER") or "twobirdsfly"
    out_dir = Path(os.environ.get("OUTPUT_DIR") or "dist")
    out_dir.mkdir(parents=True, exist_ok=True)

    stats = fetch_stats(token, login)
    print(
        f"Fetched stats for {stats['login']}: "
        f"stars={stats['stars']}, commits={stats['commits']}, "
        f"prs={stats['prs']}, issues={stats['issues']}, repos={stats['repos']}, "
        f"langs={len(stats['languages'])}"
    )

    for theme_name in ("light", "dark"):
        suffix = "" if theme_name == "light" else "-dark"
        (out_dir / f"github-stats{suffix}.svg").write_text(
            render_stats_svg(stats, theme_name), encoding="utf-8"
        )
        (out_dir / f"github-top-langs{suffix}.svg").write_text(
            render_langs_svg(stats, theme_name), encoding="utf-8"
        )

    print(f"Wrote stats SVGs to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
