#!/usr/bin/env python3
"""
Live GitHub Profile SVG Generator
==================================
Zero-dependency (stdlib Python 3) script that fetches HarshilBhuva's live
GitHub data and generates two SVGs:

  assets/contribution-city.svg  — 3D isometric contribution skyline
  assets/solar-system.svg       — Orbital solar system (languages as planets,
                                   repos as moons, recent push as comet)

Environment:
  GITHUB_TOKEN   – optional, raises rate limit from 60 to 5000 req/hr
  GITHUB_USER    – defaults to "HarshilBhuva"
"""

from __future__ import annotations

import base64
import json
import math
import os
import random
import re
import sys
import textwrap
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime
from html import escape as h
from typing import Any

# ── Config ───────────────────────────────────────────────────────────────
USERNAME = os.environ.get("GITHUB_USER", "HarshilBhuva")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")

# ── Palette (Solar System theme) ─────────────────────────────────────────
BG_DARK = "#05070f"
BG_MID = "#0b1026"
ACCENT = "#ffd36b"
ACCENT2 = "#e0b34c"
LINK_BLUE = "#3572A5"
TEXT_BRIGHT = "#e6edf3"
TEXT_DIM = "#9aa7c7"
BORDER = "#1c2541"

# Language colors (GitHub defaults)
LANG_COLORS: dict[str, str] = {
    "Python": "#3572A5",
    "Rust": "#dea584",
    "JavaScript": "#f1e05a",
    "TypeScript": "#2b7489",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "PHP": "#4F5D95",
    "Dart": "#00B4AB",
    "Shell": "#89e051",
    "C": "#555555",
    "C++": "#f34b7d",
    "Java": "#b07219",
    "Go": "#00ADD8",
    "Ruby": "#701516",
    "Swift": "#ffac45",
    "Kotlin": "#A97BFF",
    "Dockerfile": "#384d54",
    "Makefile": "#427819",
    "Jupyter Notebook": "#DA5B0B",
    "Nix": "#7e7eff",
    "HCL": "#844fba",
    "SCSS": "#c6538c",
    "Vue": "#41b883",
}

# ── HTTP helpers ─────────────────────────────────────────────────────────
def _headers() -> dict[str, str]:
    hdrs = {"Accept": "application/vnd.github+json", "User-Agent": "profile-svg-gen"}
    if TOKEN:
        hdrs["Authorization"] = f"token {TOKEN}"
    return hdrs


def gh_rest(path: str) -> Any:
    """GET from GitHub REST API v3."""
    url = f"https://api.github.com{path}" if path.startswith("/") else path
    req = urllib.request.Request(url, headers=_headers())
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def gh_graphql(query: str, variables: dict | None = None) -> Any:
    """POST to GitHub GraphQL API."""
    body = json.dumps({"query": query, "variables": variables or {}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={**_headers(), "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def fetch_avatar_data_uri(avatar_url: str) -> str:
    """Fetch avatar image and return a base64 data URI for GitHub camo compatibility."""
    if not avatar_url:
        return ""
    sep = "&" if "?" in avatar_url else "?"
    url = f"{avatar_url}{sep}s=160"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "profile-svg-gen"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read()
        mime = "image/png" if raw.startswith(b"\x89PNG") else "image/jpeg"
        b64 = base64.b64encode(raw).decode("ascii")
        return f"data:{mime};base64,{b64}"
    except Exception:
        return ""


# ── Data fetching ────────────────────────────────────────────────────────
def fetch_profile() -> dict[str, Any]:
    """Fetch user profile, repos, languages, and contribution calendar."""
    lang_counter: Counter[str] = Counter()
    lang_repos: Counter[str] = Counter()
    lang_colors: dict[str, str] = dict(LANG_COLORS)
    contributions: list[tuple[str, int]] = []
    cal_weeks: list[list[tuple[str, int]]] = []
    pinned: list[dict[str, Any]] = []
    recent_repos: list[dict[str, Any]] = []
    total_stars = 0
    total_contributions = 0

    if TOKEN:
        gql_query = """
        query($login: String!) {
          user(login: $login) {
            login
            name
            bio
            avatarUrl
            followers { totalCount }
            following { totalCount }
            contributionsCollection {
              contributionCalendar {
                totalContributions
                weeks {
                  contributionDays {
                    contributionCount
                    date
                    weekday
                  }
                }
              }
            }
            repositories(
              first: 100
              ownerAffiliations: OWNER
              isFork: false
              privacy: PUBLIC
              orderBy: {field: PUSHED_AT, direction: DESC}
            ) {
              totalCount
              nodes {
                name
                description
                url
                pushedAt
                diskUsage
                stargazerCount
                forkCount
                primaryLanguage { name color }
                languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
                  edges {
                    size
                    node { name color }
                  }
                }
              }
            }
            pinnedItems(first: 6, types: REPOSITORY) {
              nodes {
                ... on Repository {
                  name
                  description
                  stargazerCount
                  forkCount
                  primaryLanguage { name color }
                  url
                }
              }
            }
          }
        }
        """
        gql = gh_graphql(gql_query, {"login": USERNAME})
        u = gql["data"]["user"]
        cal_data = u["contributionsCollection"]["contributionCalendar"]
        total_contributions = cal_data["totalContributions"]
        cal_weeks: list[list[tuple[str, int]]] = []
        for week in cal_data["weeks"]:
            w_slots: list[tuple[str, int]] = [("", 0)] * 7
            for day in week["contributionDays"]:
                wd = day.get("weekday", 0)
                if 0 <= wd < 7:
                    w_slots[wd] = (day["date"], day["contributionCount"])
                contributions.append((day["date"], day["contributionCount"]))
            cal_weeks.append(w_slots)

        pinned = [n for n in u["pinnedItems"]["nodes"] if n]
        repo_nodes = u["repositories"]["nodes"]
        public_repos = u["repositories"]["totalCount"]
        total_stars = sum(r.get("stargazerCount", 0) for r in repo_nodes)
        recent_repos = [
            {
                "name": r["name"],
                "description": r.get("description") or "",
                "url": r.get("url") or f"https://github.com/{USERNAME}/{r['name']}",
                "pushed_at": r.get("pushedAt", ""),
                "size": r.get("diskUsage", 100),
                "stargazerCount": r.get("stargazerCount", 0),
                "forkCount": r.get("forkCount", 0),
                "primaryLanguage": r.get("primaryLanguage") or {},
            }
            for r in repo_nodes
        ]

        for r in repo_nodes:
            edges = (r.get("languages") or {}).get("edges") or []
            seen_in_repo: set[str] = set()
            for edge in edges:
                size = edge.get("size", 0)
                node = edge.get("node") or {}
                lname = node.get("name")
                lcolor = node.get("color")
                if lname and size > 0:
                    lang_counter[lname] += size
                    if lcolor:
                        lang_colors[lname] = lcolor
                    if lname not in seen_in_repo:
                        lang_repos[lname] += 1
                        seen_in_repo.add(lname)

        login = u.get("login", USERNAME)
        name = u.get("name") or login
        bio = u.get("bio") or ""
        avatar_url = u.get("avatarUrl", "")
        followers = u["followers"]["totalCount"]
        following = u["following"]["totalCount"]
    else:
        user = gh_rest(f"/users/{USERNAME}")
        repos = gh_rest(f"/users/{USERNAME}/repos?per_page=100&sort=pushed&direction=desc")
        own_repos = [r for r in repos if not r.get("fork")]
        public_repos = user.get("public_repos", len(own_repos))
        total_stars = sum(r.get("stargazers_count", 0) for r in own_repos)
        recent_repos = [
            {
                "name": r["name"],
                "description": r.get("description") or "",
                "url": r.get("html_url") or f"https://github.com/{USERNAME}/{r['name']}",
                "pushed_at": r.get("pushed_at", ""),
                "size": r.get("size", 100),
                "stargazerCount": r.get("stargazers_count", 0),
                "forkCount": r.get("forks_count", 0),
                "primaryLanguage": {
                    "name": r.get("language") or "",
                    "color": LANG_COLORS.get(r.get("language") or "", "#6ea4c7"),
                } if r.get("language") else {},
            }
            for r in own_repos
        ]

        for r in own_repos[:30]:
            full_name = r.get("full_name")
            fetched_langs = False
            if full_name:
                try:
                    repo_langs = gh_rest(f"/repos/{full_name}/languages")
                    for lname, size in repo_langs.items():
                        if size > 0:
                            lang_counter[lname] += size
                            lang_repos[lname] += 1
                    fetched_langs = True
                except Exception:
                    pass
            if not fetched_langs:
                lang = r.get("language")
                if lang:
                    lang_counter[lang] += max(r.get("size", 1), 1)
                    lang_repos[lang] += 1

        login = user.get("login", USERNAME)
        name = user.get("name") or login
        bio = user.get("bio") or ""
        avatar_url = user.get("avatar_url", "")
        followers = user.get("followers", 0)
        following = user.get("following", 0)

        # Fallback: scrape public contribution calendar HTML (no token needed)
        try:
            cal_req = urllib.request.Request(
                f"https://github.com/users/{USERNAME}/contributions",
                headers={"User-Agent": "profile-svg-gen"},
            )
            with urllib.request.urlopen(cal_req, timeout=20) as resp:
                cal_html = resp.read().decode("utf-8", errors="ignore")
            m_total = re.search(r"([\d,]+)\s+contributions?\s+in\s+the\s+last\s+year", cal_html)
            if m_total:
                total_contributions = int(m_total.group(1).replace(",", ""))
            level_map = {"0": 0, "1": 2, "2": 5, "3": 9, "4": 14}
            for dm in re.finditer(r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="(\d)"', cal_html):
                contributions.append((dm.group(1), level_map.get(dm.group(2), 0)))
            contributions.sort(key=lambda x: x[0])
        except Exception:
            pass

    busiest = max(contributions, key=lambda x: x[1]) if contributions else ("N/A", 0)
    active_days = sum(1 for _, c in contributions if c > 0)
    avatar_data_uri = fetch_avatar_data_uri(avatar_url)

    return {
        "login": login,
        "name": name,
        "avatar_url": avatar_url,
        "avatar_data_uri": avatar_data_uri,
        "followers": followers,
        "following": following,
        "public_repos": public_repos,
        "bio": bio,
        "total_stars": total_stars,
        "total_contributions": total_contributions,
        "contributions": contributions,
        "cal_weeks": cal_weeks,
        "busiest_day": busiest,
        "active_days": active_days,
        "languages": lang_counter.most_common(10),
        "lang_repos": lang_repos,
        "lang_colors": lang_colors,
        "repos": recent_repos[:20],
        "pinned": pinned,
        "recent_repo": recent_repos[0] if recent_repos else None,
    }


# ── Contribution City SVG generator ─────────────────────────────────────
def generate_contribution_city(data: dict[str, Any]) -> str:
    """Generate a 3D isometric contribution skyline SVG."""
    contributions = data["contributions"]
    total = data["total_contributions"]
    busiest_date, busiest_count = data["busiest_day"]
    active = data["active_days"]

    # Prefer structured 7-day Sun-Sat weeks from GraphQL; fall back to flat list
    cal_weeks = data.get("cal_weeks") or []
    if cal_weeks:
        weeks_grid = list(cal_weeks[-52:])
        while len(weeks_grid) < 52:
            weeks_grid.insert(0, [("", 0)] * 7)
        days = [slot for w in weeks_grid for slot in w]
    else:
        days = list(contributions[-(52 * 7):])
        while len(days) < 52 * 7:
            days.insert(0, ("", 0))

    # Find max for normalization
    max_count = max((c for _, c in days), default=1) or 1

    # Isometric projection parameters (centered in 1200x620, above y=510)
    W, H = 1200, 620
    tw, th = 11, 6  # isometric tile half-width and half-height
    max_h = 80
    ox, oy = 286, 445

    buildings: list[str] = []

    # Color scale for buildings (Solar System gold & space palette, sqrt-scaled)
    def building_color(count: int) -> tuple[str, str, str]:
        """Return (top, left, right) face colors based on intensity."""
        if count == 0:
            return ("#111833", "#0c1226", "#080c1a")
        ratio = math.sqrt(count / max_count)
        if ratio < 0.25:
            return ("#4a3714", "#36280e", "#241b09")
        elif ratio < 0.50:
            return ("#8c661c", "#6b4d14", "#4d370d")
        elif ratio < 0.75:
            return ("#cfa032", "#a87f24", "#805f18")
        else:
            return ("#ffd36b", "#e0b34c", "#b88e32")

    # Render back-to-front (week 51 -> 0, day 0 -> 6) for proper isometric overlap
    for week_idx in range(51, -1, -1):
        for day_idx in range(7):
            idx = week_idx * 7 + day_idx
            _, count = days[idx]

            # Isometric position (weeks go up-right, days go down-right)
            ix = ox + (week_idx + day_idx) * tw
            iy = oy + (day_idx - week_idx) * th

            # Building height (sqrt-scaled so normal days & spike days both read clearly)
            bh = 3 if count == 0 else int(5 + math.sqrt(count / max_count) * max_h)

            top_col, left_col, right_col = building_color(count)

            # Top face (parallelogram)
            top_path = (
                f"M{ix},{iy - bh} "
                f"l{tw},{th} l{-tw},{th} l{-tw},{-th}Z"
            )
            # Left face
            left_path = (
                f"M{ix - tw},{iy - bh + th} "
                f"l0,{bh} l{tw},{th} l0,{-bh}Z"
            )
            # Right face
            right_path = (
                f"M{ix},{iy - bh + 2 * th} "
                f"l0,{bh} l{tw},{-th} l0,{-bh}Z"
            )

            buildings.append(
                f'<path d="{left_path}" fill="{left_col}" stroke="{BG_DARK}" stroke-width=".3"/>'
                f'<path d="{right_path}" fill="{right_col}" stroke="{BG_DARK}" stroke-width=".3"/>'
                f'<path d="{top_path}" fill="{top_col}" stroke="{BG_DARK}" stroke-width=".3"/>'
            )

            # Lit windows for taller buildings
            if count > 0 and bh > 15:
                window_count = min(count, 4)
                for wi in range(window_count):
                    wy = iy - bh + th + 6 + wi * int(max(bh / 5, 6))
                    if wy < iy + th - 2:
                        buildings.append(
                            f'<rect x="{ix - 2}" y="{wy}" width="3" height="2" '
                            f'fill="#ffee77" opacity=".6" rx=".5"/>'
                        )

    # Stats panel
    stats_svg = f"""
    <g font-family="monospace" font-size="12" fill="{TEXT_DIM}">
      <text x="40" y="540" fill="{ACCENT}" font-size="14" font-weight="700" letter-spacing="2">CONTRIBUTION CITY</text>
      <text x="40" y="562">Total contributions: <tspan fill="{TEXT_BRIGHT}">{total}</tspan></text>
      <text x="40" y="580">Active days: <tspan fill="{TEXT_BRIGHT}">{active}</tspan></text>
      <text x="40" y="598">Busiest day: <tspan fill="{TEXT_BRIGHT}">{busiest_date}</tspan> ({busiest_count} commits)</text>
      <text x="1160" y="562" text-anchor="end" fill="{TEXT_DIM}" font-size="11">@{h(data['login'])} · Last 52 weeks</text>
    </g>
    """

    # Legend (Solar System gold ramp)
    legend_colors = ["#111833", "#4a3714", "#8c661c", "#cfa032", "#ffd36b"]
    legend_labels = ["0", "1-3", "4-7", "8-12", "13+"]
    legend_items = []
    for i, (col, lbl) in enumerate(zip(legend_colors, legend_labels)):
        lx = 700 + i * 80
        legend_items.append(
            f'<rect x="{lx}" y="577" width="12" height="12" rx="2" fill="{col}" stroke="{BORDER}"/>'
            f'<text x="{lx + 17}" y="588" fill="{TEXT_DIM}" font-family="monospace" font-size="10">{lbl}</text>'
        )

    # Month labels along front-bottom edge (day_idx = 6)
    month_labels = []
    if contributions:
        last_month = -1
        for week_idx in range(52):
            idx = week_idx * 7
            if idx < len(days) and days[idx][0]:
                try:
                    dt = datetime.strptime(days[idx][0], "%Y-%m-%d")
                    if dt.month != last_month:
                        last_month = dt.month
                        mx = ox + (week_idx + 6) * tw
                        my = oy + (6 - week_idx) * th + 26
                        month_labels.append(
                            f'<text x="{mx}" y="{my}" fill="{TEXT_DIM}" '
                            f'font-family="monospace" font-size="10" opacity=".65">{dt.strftime("%b")}</text>'
                        )
                except ValueError:
                    pass

    rng_stars = random.Random(77)
    city_stars = []
    for _ in range(55):
        sx = rng_stars.randint(10, W - 10)
        sy = rng_stars.randint(10, 480)
        sr = rng_stars.uniform(0.4, 1.3)
        so = rng_stars.uniform(0.20, 0.70)
        city_stars.append(f'<circle cx="{sx}" cy="{sy}" r="{sr:.1f}" fill="#fff" opacity="{so:.2f}"/>')

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img">
<title>Contribution City – {h(data['login'])}</title>
<desc>3D isometric contribution skyline showing {total} contributions over the last year</desc>
<defs>
  <linearGradient id="cc-bg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="{BG_MID}"/>
    <stop offset="1" stop-color="{BG_DARK}"/>
  </linearGradient>
</defs>
<rect width="{W}" height="{H}" rx="16" fill="url(#cc-bg)"/>
<rect x="1" y="1" width="{W-2}" height="{H-2}" rx="15" fill="none" stroke="{BORDER}" stroke-width="1"/>
{''.join(city_stars)}
<!-- Header -->
<text x="40" y="38" fill="{ACCENT}" font-family="monospace" font-size="12" letter-spacing="3">SOLAR SYSTEM // CONTRIBUTION CITY</text>
<text x="40" y="62" fill="{TEXT_BRIGHT}" font-family="Arial,Helvetica,sans-serif" font-size="22" font-weight="700">{h(data.get('name', USERNAME))}'s Contribution City</text>
<!-- Skyline -->
<g>
{''.join(month_labels)}
{''.join(buildings)}
</g>
<!-- Ground reflection -->
<rect x="40" y="520" width="{W-80}" height="1" fill="{BORDER}" opacity=".4"/>
{stats_svg}
{''.join(legend_items)}
</svg>"""

    return svg


# ── Solar Orbits SVG generator (reverse-engineered from solar-orbits.svg) ─
LANG_SYMBOLS: dict[str, tuple[str, str]] = {
    "python": (
        "lg-python",
        '<path d="M14.25.18l.9.2.73.26.59.3.45.32.34.34.25.34.16.33.1.3.04.26.02.2-.01.13V8.5l-.05.63-.13.55-.21.46-.26.38-.3.31-.33.25-.35.19-.35.14-.33.1-.3.07-.26.04-.21.02H8.77l-.69.05-.59.14-.5.22-.41.27-.33.32-.27.35-.2.36-.15.37-.1.35-.07.32-.04.27-.02.21v3.06H3.17l-.21-.03-.28-.07-.32-.12-.35-.18-.36-.26-.36-.36-.35-.46-.32-.59-.28-.73-.21-.88-.14-1.05-.05-1.23.06-1.22.16-1.04.24-.87.32-.71.36-.57.4-.44.42-.33.42-.24.4-.16.36-.1.32-.05.24-.01h.16l.06.01h8.16v-.83H6.18l-.01-2.75-.02-.37.05-.34.11-.31.17-.28.25-.26.31-.23.38-.2.44-.18.51-.15.58-.12.64-.1.71-.06.77-.04.84-.02 1.27.05zm-6.3 1.98l-.23.33-.08.41.08.41.23.34.33.22.41.09.41-.09.33-.22.23-.34.08-.41-.08-.41-.23-.33-.33-.22-.41-.09-.41.09zm13.09 3.95l.28.06.32.12.35.18.36.27.36.35.35.47.32.59.28.73.21.88.14 1.04.05 1.23-.06 1.23-.16 1.04-.24.86-.32.71-.36.57-.4.45-.42.33-.42.24-.4.16-.36.09-.32.05-.24.02-.16-.01h-8.22v.82h5.84l.01 2.76.02.36-.05.34-.11.31-.17.29-.25.25-.31.24-.38.2-.44.17-.51.15-.58.13-.64.09-.71.07-.77.04-.84.01-1.27-.04-1.07-.14-.9-.2-.73-.25-.59-.3-.45-.33-.34-.34-.25-.34-.16-.33-.1-.3-.04-.25-.02-.2.01-.13v-5.34l.05-.64.13-.54.21-.46.26-.38.3-.32.33-.24.35-.2.35-.14.33-.1.3-.06.26-.04.21-.02.13-.01h5.84l.69-.05.59-.14.5-.21.41-.28.33-.32.27-.35.2-.36.15-.36.1-.35.07-.32.04-.28.02-.21V6.07h2.09l.14.01zm-6.47 14.25l-.23.33-.08.41.08.41.23.33.33.23.41.08.41-.08.33-.23.23-.33.08-.41-.08-.41-.23-.33-.33-.23-.41-.08-.41.08z"/>',
    ),
    "typescript": (
        "lg-typescript",
        '<path d="M1.125 0C.502 0 0 .502 0 1.125v21.75C0 23.498.502 24 1.125 24h21.75c.623 0 1.125-.502 1.125-1.125V1.125C24 .502 23.498 0 22.875 0zm17.363 9.75c.612 0 1.154.037 1.627.111a6.38 6.38 0 0 1 1.306.34v2.458a3.95 3.95 0 0 0-.643-.361 5.093 5.093 0 0 0-.717-.26 5.453 5.453 0 0 0-1.426-.2c-.3 0-.573.028-.819.086a2.1 2.1 0 0 0-.623.242c-.17.104-.3.229-.393.374a.888.888 0 0 0-.14.49c0 .196.053.373.156.529.104.156.252.304.443.444s.423.276.696.41c.273.135.582.274.926.416.47.197.892.407 1.266.628.374.222.695.473.963.753.268.279.472.598.614.957.142.359.214.776.214 1.253 0 .657-.125 1.21-.373 1.656a3.033 3.033 0 0 1-1.012 1.085 4.38 4.38 0 0 1-1.487.596c-.566.12-1.163.18-1.79.18a9.916 9.916 0 0 1-1.84-.164 5.544 5.544 0 0 1-1.512-.493v-2.63a5.033 5.033 0 0 0 3.237 1.2c.333 0 .624-.03.872-.09.249-.06.456-.144.623-.25.166-.108.29-.234.373-.38a1.023 1.023 0 0 0-.074-1.089 2.12 2.12 0 0 0-.537-.5 5.597 5.597 0 0 0-.807-.444 27.72 27.72 0 0 0-1.007-.436c-.918-.383-1.602-.852-2.053-1.405-.45-.553-.676-1.222-.676-2.005 0-.614.123-1.141.369-1.582.246-.441.58-.804 1.004-1.089a4.494 4.494 0 0 1 1.47-.629 7.536 7.536 0 0 1 1.77-.201zm-15.113.188h9.563v2.166H9.506v9.646H6.789v-9.646H3.375z"/>',
    ),
    "jupyter notebook": (
        "lg-jupyter",
        '<path d="M7.157 22.201A1.784 1.799 0 0 1 5.374 24a1.784 1.799 0 0 1-1.784-1.799 1.784 1.799 0 0 1 1.784-1.799 1.784 1.799 0 0 1 1.783 1.799zM20.582 1.427a1.415 1.427 0 0 1-1.415 1.428 1.415 1.427 0 0 1-1.416-1.428A1.415 1.427 0 0 1 19.167 0a1.415 1.427 0 0 1 1.415 1.427zM4.992 3.336A1.047 1.056 0 0 1 3.946 4.39a1.047 1.056 0 0 1-1.047-1.055A1.047 1.056 0 0 1 3.946 2.28a1.047 1.056 0 0 1 1.046 1.056zm7.336 1.517c3.769 0 7.06 1.38 8.768 3.424a9.363 9.363 0 0 0-3.393-4.547 9.238 9.238 0 0 0-5.377-1.728A9.238 9.238 0 0 0 6.95 3.73a9.363 9.363 0 0 0-3.394 4.547c1.713-2.04 5.004-3.424 8.772-3.424zm.001 13.295c-3.768 0-7.06-1.381-8.768-3.425a9.363 9.363 0 0 0 3.394 4.547A9.238 9.238 0 0 0 12.33 21a9.238 9.238 0 0 0 5.377-1.729 9.363 9.363 0 0 0 3.393-4.547c-1.712 2.044-5.003 3.425-8.772 3.425Z"/>',
    ),
    "rust": (
        "lg-rust",
        '<path d="M23.8346 11.7033l-1.0073-.6236a13.7268 13.7268 0 00-.0283-.2936l.8656-.8069a.3483.3483 0 00-.1154-.578l-1.1066-.414a8.4958 8.4958 0 00-.087-.2856l.6904-.9587a.3462.3462 0 00-.2257-.5446l-1.1663-.1894a9.3574 9.3574 0 00-.1407-.2622l.49-1.0761a.3437.3437 0 00-.0274-.3361.3486.3486 0 00-.3006-.154l-1.1845.0416a6.7444 6.7444 0 00-.1873-.2268l.2723-1.153a.3472.3472 0 00-.417-.4172l-1.1532.2724a14.0183 14.0183 0 00-.2278-.1873l.0415-1.1845a.3442.3442 0 00-.49-.328l-1.076.491c-.0872-.0476-.1742-.0952-.2623-.1407l-.1903-1.1673A.3483.3483 0 0016.256.955l-.9597.6905a8.4867 8.4867 0 00-.2855-.086l-.414-1.1066a.3483.3483 0 00-.5781-.1154l-.8069.8666a9.2936 9.2936 0 00-.2936-.0284L12.2946.1683a.3462.3462 0 00-.5892 0l-.6236 1.0073a13.7383 13.7383 0 00-.2936.0284L9.9803.3374a.3462.3462 0 00-.578.1154l-.4141 1.1065c-.0962.0274-.1903.0567-.2855.086L7.744.955a.3483.3483 0 00-.5447.2258L7.009 2.348a9.3574 9.3574 0 00-.2622.1407l-1.0762-.491a.3462.3462 0 00-.49.328l.0416 1.1845a7.9826 7.9826 0 00-.2278.1873L3.8413 3.425a.3472.3472 0 00-.4171.4171l.2713 1.1531c-.0628.075-.1255.1509-.1863.2268l-1.1845-.0415a.3462.3462 0 00-.328.49l.491 1.0761a9.167 9.167 0 00-.1407.2622l-1.1662.1894a.3483.3483 0 00-.2258.5446l.6904.9587a13.303 13.303 0 00-.087.2855l-1.1065.414a.3483.3483 0 00-.1155.5781l.8656.807a9.2936 9.2936 0 00-.0283.2935l-1.0073.6236a.3442.3442 0 000 .5892l1.0073.6236c.008.0982.0182.1964.0283.2936l-.8656.8079a.3462.3462 0 00.1155.578l1.1065.4141c.0273.0962.0567.1914.087.2855l-.6904.9587a.3452.3452 0 00.2268.5447l1.1662.1893c.0456.088.0922.1751.1408.2622l-.491 1.0762a.3462.3462 0 00.328.49l1.1834-.0415c.0618.0769.1235.1528.1873.2277l-.2713 1.1541a.3462.3462 0 00.4171.4161l1.153-.2713c.075.0638.151.1255.2279.1863l-.0415 1.1845a.3442.3442 0 00.49.327l1.0761-.49c.087.0486.1741.0951.2622.1407l.1903 1.1662a.3483.3483 0 00.5447.2268l.9587-.6904a9.299 9.299 0 00.2855.087l.414 1.1066a.3452.3452 0 00.5781.1154l.8079-.8656c.0972.0111.1954.0203.2936.0294l.6236 1.0073a.3472.3472 0 00.5892 0l.6236-1.0073c.0982-.0091.1964-.0183.2936-.0294l.8069.8656a.3483.3483 0 00.578-.1154l.4141-1.1066a8.4626 8.4626 0 00.2855-.087l.9587.6904a.3452.3452 0 00.5447-.2268l.1903-1.1662c.088-.0456.1751-.0931.2622-.1407l1.0762.49a.3472.3472 0 00.49-.327l-.0415-1.1845a6.7267 6.7267 0 00.2267-.1863l1.1531.2713a.3472.3472 0 00.4171-.416l-.2713-1.1542c.0628-.0749.1255-.1508.1863-.2278l1.1845.0415a.3442.3442 0 00.328-.49l-.49-1.076c.0475-.0872.0951-.1742.1407-.2623l1.1662-.1893a.3483.3483 0 00.2258-.5447l-.6904-.9587.087-.2855 1.1066-.414a.3462.3462 0 00.1154-.5781l-.8656-.8079c.0101-.0972.0202-.1954.0283-.2936l1.0073-.6236a.3442.3442 0 000-.5892zm-6.7413 8.3551a.7138.7138 0 01.2986-1.396.714.714 0 11-.2997 1.396zm-.3422-2.3142a.649.649 0 00-.7715.5l-.3573 1.6685c-1.1035.501-2.3285.7795-3.6193.7795a8.7368 8.7368 0 01-3.6951-.814l-.3574-1.6684a.648.648 0 00-.7714-.499l-1.473.3158a8.7216 8.7216 0 01-.7613-.898h7.1676c.081 0 .1356-.0141.1356-.088v-2.536c0-.074-.0536-.0881-.1356-.0881h-2.0966v-1.6077h2.2677c.2065 0 1.1065.0587 1.394 1.2088.0901.3533.2875 1.5044.4232 1.8729.1346.413.6833 1.2381 1.2685 1.2381h3.5716a.7492.7492 0 00.1296-.0131 8.7874 8.7874 0 01-.8119.9526zM6.8369 20.024a.714.714 0 11-.2997-1.396.714.714 0 01.2997 1.396zM4.1177 8.9972a.7137.7137 0 11-1.304.5791.7137.7137 0 011.304-.579zm-.8352 1.9813l1.5347-.6824a.65.65 0 00.33-.8585l-.3158-.7147h1.2432v5.6025H3.5669a8.7753 8.7753 0 01-.2834-3.348zm6.7343-.5437V8.7836h2.9601c.153 0 1.0792.1772 1.0792.8697 0 .575-.7107.7815-1.2948.7815zm10.7574 1.4862c0 .2187-.008.4363-.0243.651h-.9c-.09 0-.1265.0586-.1265.1477v.413c0 .973-.5487 1.1846-1.0296 1.2382-.4576.0517-.9648-.1913-1.0275-.4717-.2704-1.5186-.7198-1.8436-1.4305-2.4034.8817-.5599 1.799-1.386 1.799-2.4915 0-1.1936-.819-1.9458-1.3769-2.3153-.7825-.5163-1.6491-.6195-1.883-.6195H5.4682a8.7651 8.7651 0 014.907-2.7699l1.0974 1.151a.648.648 0 00.9182.0213l1.227-1.1743a8.7753 8.7753 0 016.0044 4.2762l-.8403 1.8982a.652.652 0 00.33.8585l1.6178.7188c.0283.2875.0425.577.0425.8717zm-9.3006-9.5993a.7128.7128 0 11.984 1.0316.7137.7137 0 01-.984-1.0316zm8.3389 6.71a.7107.7107 0 01.9395-.3625.7137.7137 0 11-.9405.3635z"/>',
    ),
    "tex": (
        "lg-latex",
        '<path d="M2.176 2.814c.233.42.476.78.73 1.09.247-.013 1.132.456 1.312.523.508.282 1.063.63 1.567.966.505.337.96.662 1.272.9.156.12.278.218.352.286a.483.483 0 01.078.082.08.08 0 01.01.021.06.06 0 01-.004.047.057.057 0 01-.04.03.077.077 0 01-.028 0c-.057 0-.203-.163-.497-.415a23.474 23.474 0 00-2.759-1.827c-.504-.28-.956-.542-1.264-.613a2.322 2.322 0 00-.36-.025 2.706 2.706 0 00-.788.133c.494.414.91.716 1.28.949-.57-.182-1.182-.21-1.902.133.526.329.967.567 1.354.745 1.103.156 2.258.696 3.224 1.309.483.307.904.615 1.219.867.157.125.29.237.39.328.098.091.174.154.197.21.03.073-.019.104-.084.058-.032-.022-.088-.102-.184-.191a7.35 7.35 0 00-.384-.327c-.312-.25-.729-.552-1.209-.857-.893-.562-2.232-1.013-3.173-1.397-.602-.11-1.225-.06-1.906.39.449.2.837.349 1.182.463.812 0 1.892.365 2.935.922 1.042.556 2.04 1.214 2.523 1.774.066.077-.016.126-.074.07-.52-.495-1.463-1.204-2.498-1.756-.639-.337-2.153-1.01-2.886-1.01l.004.002c-.567.02-1.13.195-1.679.716.477.118.885.196 1.244.249-.44.088-.87.3-1.289.722.324.07.616.122.882.162-.328.159-.639.404-.923.78.373.03.703.042 1 .044-.36.166-.696.43-.996.85.533.027.98.025 1.364.003-.422.172-.812.464-1.145.968.662.01 1.188-.022 1.628-.076l-.006.002c.99-.073 2.297.127 2.962.847.052.057-.024.118-.072.074-.648-.58-1.493-.827-2.89-.921h-.002c-.543.149-1.046.446-1.46 1.074.536.008.982-.013 1.366-.05-.469.257-.873.644-1.139 1.306.483-.092.888-.19 1.237-.292-.363.265-.668.636-.873 1.194.324-.072.612-.146.871-.221a2.519 2.519 0 00-.513 1.095c.352-.13.655-.254.926-.377-.257.3-.453.681-.55 1.19.495-.199.899-.388 1.238-.568-.31.333-.543.76-.635 1.356a11.816 11.816 0 001.442-.744c-.433.362-.764.843-.879 1.587.788-.348 1.339-.663 1.767-.955-.184.372-.282.806-.235 1.348.762-.584 1.243-1.056 1.602-1.473-.024.269-.003.56.077.884.546-.939 1.089-1.212 1.65-1.526-.895.451-.762.79-.762 1.184.683-.72 1.635-1.482 1.927-1.96-.39.585-.547 1.14-.65 1.63-1.993 1.054-3.207 1.329-4.568 1.75.528.194 1.093.383.859.652l-.624.622c.399-.124.805-.3 1.158-.059-.035.327-.447.492-.8.683.621-.224.756-.172.92-.12.081.393-.203.603-.388.862 1.565-1.19 3.606-2.13 5.044-2.522 2.022-.681 4.63-1.389 5.339-3.115l.712-2.847-.004.004c-.111-.034-.246-.063-.35-.133a.651.651 0 01-.235-.297c-.252.065-.44.03-.56-.088-.117-.117-.167-.296-.203-.491-.203.041-.362.016-.467-.077-.116-.101-.17-.26-.198-.444l-.008-.039.037-.015a.842.842 0 00.302-.194.257.257 0 00.07-.225l-.006-.037.03-.016c.163-.093.345-.169.428-.28a.274.274 0 00.053-.21.88.88 0 00-.155-.357l-.027-.04.04-.027c.118-.09.244-.179.308-.26.032-.04.048-.076.047-.11 0-.033-.015-.07-.064-.117l-.098-.094.135.006c.213.01.395-.007.538-.053a.504.504 0 00.274-.197c-.007-.033-.02-.063-.02-.098a.484.484 0 01.967 0c0 .044-.015.084-.026.125.177.014.347.01.507-.06l.002.001.035-.013c.236-.085.334.045.72-.456-1.69-2.19-4.157-.635-4.977 1.622-.21.576-1.405.578-1.751 0-1.37-2.95-5.53-6.068-9.07-7.218zm.86 2.145c.906.293 1.913.782 2.77 1.328.43.273.813.543 1.114.779.301.236.566.473.62.575.054.102 0 .14-.082.06-.081-.078-.303-.32-.6-.553-.298-.234-.68-.505-1.106-.777-.775-.49-1.982-.958-2.716-1.412zm-1.7 2.7c1.116.014 2.35.447 3.434.997.541.275 1.023.567 1.395.83.372.263.672.524.734.657.061.134-.02.13-.087.055a4.401 4.401 0 00-.704-.626 11.47 11.47 0 00-1.385-.826C3.76 8.264 2.439 7.82 1.336 7.66zm14.916.772a.381.381 0 100 .762.381.381 0 000-.762zM1.7 8.478c.822.072 1.72.368 2.534.75 1.086.509 2.035 1.158 2.434 1.667.035.045-.014.131-.08.062-.428-.44-1.322-1.131-2.397-1.635-.913-.421-2.282-.87-3.262-.78.251-.03.497-.088.771-.064zm16.339.01c-.366.475-.53.423-.703.464.094.43.35.586.585.77l-.06.012c2.315-.447 4.186-.286 6.139-.236l-5.961-1.01zm-.178 1.246h-.002l-.004.016.006-.016zm-.625-.757c-.183.074-.373.076-.563.059a.477.477 0 01-.42.26.483.483 0 01-.435-.278.609.609 0 01-.274.188c-.139.045-.308.057-.493.055.02.035.054.068.055.104a.273.273 0 01-.069.174c-.073.092-.189.17-.295.248.087.141.137.26.149.362a.39.39 0 01-.07.284c-.106.14-.288.21-.439.293a.374.374 0 01-.09.268.89.89 0 01-.297.198c.027.156.074.283.154.354.086.076.211.103.425.047l.055-.014.01.055c.033.207.088.385.187.483.1.099.244.135.503.055l.049-.015.016.048c.05.142.12.223.209.282.087.06.247.112.358.147.798-.869 1.525-1.772 1.884-2.86-.225-.177-.506-.338-.609-.797zm-16.23.386c1.165-.08 2.283.196 3.202.626.92.43 1.658.939 1.974 1.307.075.087-.019.12-.072.072a8.187 8.187 0 00-1.947-1.29c-.904-.414-2.193-.644-3.157-.715zm.864.802c.61.02 1.24.155 1.806.352.756.262 1.421.614 1.747.98.045.05-.007.127-.074.069-.349-.304-.961-.693-1.706-.951-.574-.195-1.613-.369-2.268-.397.197-.022.292-.06.495-.053zm1.05 1.788c.423.034.886.133 1.341.407.043.026.049.136-.049.09-.856-.402-1.326-.49-2.457-.31.386-.128.74-.221 1.164-.187zm-.04.788c.4-.035.784-.002 1.297.204.044.018.08.126-.033.094-.857-.243-1.167-.328-2.287.104.28-.229.622-.366 1.023-.402zm1.285.687c.317-.023.635-.026.934.006.052.006.055.105-.006.102a7.87 7.87 0 00-1.837.115c-.243.046-.423.043-1.405.458.287-.233.794-.452 1.385-.56a8.91 8.91 0 01.93-.12zm1.28.49c.099.003.062.104.006.103-.728-.01-1.304.132-1.875.295a9.78 9.78 0 00-1.318.525c.283-.23.713-.457 1.291-.622.579-.166 1.248-.326 1.896-.302zm.528.398c.036-.005.105.084.018.1-.73.137-1.244.267-1.794.454-.216.074-.58.207-1.243.587.26-.269.656-.492 1.213-.68.558-.19 1.196-.37 1.806-.46zm.311.507c.075-.012.097.087.02.102-1.217.241-1.76.556-2.54 1.144.504-.523 1.297-1.051 2.52-1.246zm.595.448c.087-.013.11.087.021.1-.872.13-1.477.553-2.255 1.33.295-.493 1.004-1.24 2.234-1.43zm.372.39c.046-.006.114.073.023.1a2.634 2.634 0 00-.669.3c-.182.118-.3.2-.597.507.111-.245.296-.434.542-.59.247-.157.509-.293.7-.317z"/>',
    ),
    "javascript": (
        "lg-javascript",
        '<path d="M0 0h24v24H0V0zm22.034 18.276c-.175-1.095-.888-2.015-3.003-2.873-.736-.345-1.554-.585-1.797-1.14-.091-.33-.105-.51-.046-.705.15-.646.915-.84 1.515-.66.39.12.75.42.976.9 1.034-.676 1.034-.676 1.755-1.125-.27-.42-.404-.601-.586-.78-.63-.705-1.469-1.065-2.834-1.034l-.705.089c-.676.165-1.32.525-1.71 1.005-1.14 1.291-.811 3.541.569 4.471 1.365 1.02 3.361 1.244 3.616 2.205.24 1.17-.87 1.545-1.966 1.41-.811-.18-1.26-.586-1.755-1.336l-1.83 1.051c.21.48.45.689.81 1.109 1.74 1.756 6.09 1.666 6.871-1.004.029-.09.24-.705.074-1.65l.046.067zm-8.983-7.245h-2.248c0 1.938-.009 3.864-.009 5.805 0 1.232.063 2.363-.138 2.711-.33.689-1.18.601-1.566.48-.396-.196-.597-.466-.83-.855-.063-.105-.11-.196-.127-.196l-1.825 1.125c.305.63.75 1.172 1.324 1.517.855.51 2.004.675 3.207.405.783-.226 1.458-.691 1.811-1.411.51-.93.402-2.07.397-3.346.012-2.054 0-4.109 0-6.179l.004-.056z"/>',
    ),
    "html": (
        "lg-html",
        '<path d="M1.5 0h21l-1.91 21.563L11.977 24l-8.564-2.438L1.5 0zm7.031 9.75l-.232-2.718 10.059.003.23-2.622L5.412 4.41l.698 8.01h9.126l-.326 3.426-2.91.804-2.955-.81-.188-2.11H6.248l.33 4.171L12 19.351l5.379-1.443.744-8.157H8.531z"/>',
    ),
    "css": (
        "lg-css",
        '<path d="M1.5 0h21l-1.91 21.563L11.977 24l-8.565-2.438L1.5 0zm17.09 4.413L5.41 4.41l.213 2.622 10.125.002-.255 2.716h-6.64l.24 2.573h6.182l-.366 3.523-2.91.804-2.956-.81-.188-2.11h-2.61l.29 3.855L12 19.288l5.373-1.53L18.59 4.414z"/>',
    ),
    "shell": (
        "lg-shell",
        '<path d="M2 4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h20a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2H2zm3.7 4.3 4.2 3.7-4.2 3.7-1.4-1.5 2.5-2.2-2.5-2.2 1.4-1.5zM12 15h6v2h-6v-2z"/>',
    ),
    "go": (
        "lg-go",
        '<path d="M1.811 10.231c-.047 0-.058-.023-.035-.059l.246-.315c.023-.035.081-.058.128-.058h4.172c.046 0 .058.035.035.07l-.199.303c-.023.036-.082.07-.117.07l-4.23-.011zM.047 11.306c-.047 0-.059-.023-.035-.058l.245-.316c.023-.035.082-.058.128-.058h5.328c.047 0 .07.035.058.07l-.093.28c-.012.047-.058.07-.105.07l-5.527.012zm2.828 1.075c-.047 0-.059-.035-.035-.07l.163-.292c.023-.035.07-.07.117-.07h2.337c.047 0 .07.035.07.082l-.023.28c0 .047-.047.082-.082.082l-2.547-.012zm12.129-2.243c-.736.187-1.238.327-1.963.514-.175.047-.187.058-.339-.117-.175-.199-.304-.327-.549-.444-.736-.362-1.449-.257-2.115.175-.794.514-1.203 1.274-1.192 2.22.012.935.654 1.706 1.577 1.835.795.105 1.46-.175 1.987-.771.105-.129.198-.269.315-.433H10.46c-.245 0-.304-.152-.222-.35.152-.362.432-.97.596-1.274a.315.315 0 0 1 .292-.187h4.253c-.023.316-.023.631-.07.947a4.983 4.983 0 0 1-.958 2.29c-.841 1.11-1.939 1.8-3.33 1.986-1.145.152-2.208-.07-3.143-.771-.864-.654-1.355-1.519-1.484-2.594-.152-1.273.222-2.418.993-3.423.83-1.087 1.928-1.776 3.272-2.022 1.1-.198 2.15-.07 3.096.573.62.409 1.064.958 1.356 1.636.07.105.023.164-.117.199z"/>',
    ),
    "default": (
        "lg-default",
        '<path d="M8.7 16.6L4.1 12l4.6-4.6L7.3 6l-6 6 6 6 1.4-1.4zm6.6 0l4.6-4.6-4.6-4.6L16.7 6l6 6-6 6-1.4-1.4z"/>',
    ),
}

LIGHT_PLANET_HEXES = {"#dea584", "#f1e05a", "#89e051", "#ffd36b", "#e34c26"}


def _is_light_hex(hex_color: str) -> bool:
    c = hex_color.strip().lower()
    if c in LIGHT_PLANET_HEXES:
        return True
    if c.startswith("#") and len(c) == 7:
        r = int(c[1:3], 16)
        g = int(c[3:5], 16)
        b = int(c[5:7], 16)
        luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
        return luminance > 0.62
    return False


def generate_solar_orbits(data: dict[str, Any]) -> str:
    """Generate the animated solar-orbits SVG with public repositories in orbit."""
    W, H = 880, 520
    cx, cy = 440, 270

    lang_colors = data.get("lang_colors", LANG_COLORS)
    all_repos = data.get("repos", [])
    pinned = data.get("pinned", [])
    login_lower = data.get("login", USERNAME).lower()

    # Select up to 6 public non-profile repos (pinned first, then recently pushed)
    seen_names: set[str] = set()
    orbit_repos: list[dict[str, Any]] = []
    for r in pinned + all_repos:
        rname = r.get("name", "")
        if not rname or rname in seen_names:
            continue
        if rname.lower() == login_lower and len(all_repos) > 5:
            continue
        seen_names.add(rname)
        orbit_repos.append(r)
        if len(orbit_repos) >= 6:
            break

    repo_summary_parts = []
    for r in orbit_repos:
        plang = (r.get("primaryLanguage") or {}).get("name") or "Code"
        repo_summary_parts.append(f"{r['name']} ({plang})")
    aria_label = f"{data.get('name', data['login'])}'s public repositories in orbit: {', '.join(repo_summary_parts)}"

    # Collect needed symbols
    used_symbols: list[str] = []
    seen_sym: set[str] = set()
    for r in orbit_repos:
        plang = (r.get("primaryLanguage") or {}).get("name") or ""
        sym_id, sym_path = LANG_SYMBOLS.get(plang.lower(), LANG_SYMBOLS["default"])
        if sym_id not in seen_sym:
            used_symbols.append(f'<symbol id="{sym_id}" viewBox="0 0 24 24">{sym_path}</symbol>')
            seen_sym.add(sym_id)

    # Deterministic 110-star background field
    rng = random.Random(42)
    stars_svg = []
    for _ in range(110):
        sx = rng.randint(4, W)
        sy = rng.randint(4, H)
        sr = rng.uniform(0.4, 1.3)
        so = rng.uniform(0.20, 0.79)
        stars_svg.append(f'<circle cx="{sx}" cy="{sy}" r="{sr:.1f}" fill="#fff" opacity="{so:.2f}"/>')

    # Orbits & animated repository planets
    n_orbits = max(len(orbit_repos), 1)
    rx_step = 42 if n_orbits >= 6 else 50
    rx_base = 120 if n_orbits >= 6 else 130
    orbit_durations = [18.0, 29.3, 42.4, 56.9, 72.8, 88.5]
    orbit_begins = [0.0, 18.1, 10.0, 48.6, 34.4, 62.0]
    orbit_elements = []

    max_size = max((r.get("size", 100) for r in orbit_repos), default=100) or 100
    pinned_names = {p.get("name") for p in pinned}

    for i, repo in enumerate(orbit_repos):
        rx = rx_base + i * rx_step
        ry = rx // 2
        plang = (repo.get("primaryLanguage") or {}).get("name") or "Code"
        pcolor = (repo.get("primaryLanguage") or {}).get("color") or lang_colors.get(plang, "#6ea4c7")
        icon_fill = "#1f2328" if _is_light_hex(pcolor) else "#ffffff"

        # Planet radius scaled by repo size + star boost (clamped 14..26)
        size_ratio = math.sqrt(max(repo.get("size", 50), 10) / max_size)
        stars = repo.get("stargazerCount", 0)
        is_pin_boost = 2.0 if repo["name"] in pinned_names else 0.0
        planet_r = round(max(13.5, min(26.0, 13.5 + size_ratio * 9.5 + min(stars, 5) * 0.6 + is_pin_boost)), 1)
        icon_size = round(planet_r * 1.04, 1)
        icon_offset = round(-icon_size / 2, 1)
        label_y = round(planet_r + 16)

        sym_id, _ = LANG_SYMBOLS.get(plang.lower(), LANG_SYMBOLS["default"])

        # Orbiting moons: 1 moon if pinned or has stars, +1 if has forks
        moon_count = 1 if (repo["name"] in pinned_names or stars > 0) else 0
        if repo.get("forkCount", 0) > 0:
            moon_count += 1
        moons_svg = []
        for m in range(moon_count):
            m_dur = 4 + m * 2
            m_cx = round(planet_r + 9 + m * 7, 1)
            moons_svg.append(
                f'<g><animateTransform attributeName="transform" type="rotate" from="0" to="360" '
                f'dur="{m_dur}s" repeatCount="indefinite"/>'
                f'<circle cx="{m_cx}" cy="0" r="2.6" fill="#d8dee9"/></g>'
            )

        dur = orbit_durations[i] if i < len(orbit_durations) else 18.0 + i * 14.0
        begin = orbit_begins[i] if i < len(orbit_begins) else (i * 11.3) % dur
        x_start = cx - rx
        d_path = f"M{x_start},{cy} a{rx},{ry} 0 1,0 {rx * 2},0 a{rx},{ry} 0 1,0 -{rx * 2},0"

        label_text = repo["name"]
        if stars > 0:
            label_text = f"{repo['name']} ★{stars}"

        orbit_elements.append(
            f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="none" stroke="#ffffff" stroke-opacity=".12" stroke-dasharray="3 6"/>'
            f'<path id="orbit{i}" d="{d_path}" fill="none"/>'
            f'<g><g>'
            f'<circle r="{planet_r}" fill="{pcolor}"/>'
            f'<circle r="{planet_r}" fill="url(#shade)"/>'
            f'<use href="#{sym_id}" x="{icon_offset}" y="{icon_offset}" width="{icon_size}" height="{icon_size}" fill="{icon_fill}"/>'
            f'{"".join(moons_svg)}'
            f'<text y="{label_y}" font-family="ui-monospace,SFMono-Regular,\'SF Mono\',Menlo,Consolas,monospace" font-size="11" fill="#e6edf3" text-anchor="middle">{h(label_text)}</text>'
            f'</g><animateMotion dur="{dur:.1f}s" begin="-{begin:.1f}s" repeatCount="indefinite">'
            f'<mpath href="#orbit{i}" xlink:href="#orbit{i}"/></animateMotion></g>'
        )

    # Central Sun + Avatar
    avatar_uri = data.get("avatar_data_uri", "")
    if avatar_uri:
        avatar_el = (
            f'<image href="{avatar_uri}" xlink:href="{avatar_uri}" '
            f'x="406" y="236" width="68" height="68" clip-path="url(#face)"/>'
        )
    else:
        initials = h((data.get("login", "HB")[:2]).upper())
        avatar_el = (
            f'<circle cx="{cx}" cy="{cy}" r="34" fill="#0d1326"/>'
            f'<text x="{cx}" y="{cy + 7}" text-anchor="middle" fill="#ffd36b" '
            f'font-family="ui-monospace,SFMono-Regular,monospace" font-size="20" font-weight="700">{initials}</text>'
        )

    sun_svg = (
        f'<circle cx="{cx}" cy="{cy}" r="90" fill="url(#sunglow)" class="pulse" style="transform-origin:{cx}px {cy}px"/>'
        f'<circle cx="{cx}" cy="{cy}" r="38" fill="#ffd36b"/>'
        f'{avatar_el}'
    )

    # Comets (up to 3 most recently pushed repos)
    comets_svg = []
    for k, repo in enumerate(all_repos[:3]):
        delay = k * 4
        y_start = 60 + k * 70
        y_end = 200 + k * 70
        comets_svg.append(
            f'<g class="comet" style="animation-delay:{delay}s">'
            f'<line x1="0" y1="0" x2="-90" y2="-24" stroke="#ffffff" stroke-opacity=".6" stroke-width="2"/>'
            f'<circle r="3.5" fill="#fff"/>'
            f'<text x="8" y="-6" font-family="ui-monospace,SFMono-Regular,\'SF Mono\',Menlo,Consolas,monospace" font-size="11" fill="#ffffff" opacity=".85">{h(repo["name"])}</text>'
            f'<animateMotion dur="12s" begin="{delay}s" repeatCount="indefinite" path="M-60,{y_start} L1000,{y_end}"/>'
            f'</g>'
        )

    login_upper = h(data["login"].upper())

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{h(aria_label)}">'
        f'<style>'
        f'.pulse{{animation:pulse 4s ease-in-out infinite}}'
        f'@keyframes pulse{{50%{{transform:scale(1.12)}}}}'
        f'.comet{{opacity:0;animation:cm 12s linear infinite}}'
        f'@keyframes cm{{0%{{opacity:0}}5%{{opacity:1}}60%{{opacity:1}}70%{{opacity:0}}100%{{opacity:0}}}}'
        f'@media (prefers-reduced-motion: reduce){{*{{animation:none!important}}}}'
        f'</style>'
        f'<defs>{"".join(used_symbols)}</defs>'
        f'<defs>'
        f'<clipPath id="space"><rect width="{W}" height="{H}" rx="16"/></clipPath>'
        f'<radialGradient id="sunglow"><stop offset="0" stop-color="#ffd36b" stop-opacity=".55"/>'
        f'<stop offset="1" stop-color="#ffd36b" stop-opacity="0"/></radialGradient>'
        f'<clipPath id="face"><circle cx="{cx}" cy="{cy}" r="34"/></clipPath>'
        f'<radialGradient id="shade" cx=".35" cy=".3" r=".8">'
        f'<stop offset="0" stop-color="#fff" stop-opacity=".28"/>'
        f'<stop offset=".55" stop-color="#fff" stop-opacity="0"/>'
        f'<stop offset="1" stop-color="#000" stop-opacity=".35"/></radialGradient>'
        f'</defs>'
        f'<g clip-path="url(#space)">'
        f'<rect width="{W}" height="{H}" fill="#05070f"/>'
        f'{"".join(stars_svg)}'
        f'{"".join(orbit_elements)}'
        f'{sun_svg}'
        f'{"".join(comets_svg)}'
        f'<text x="24" y="34" font-family="ui-monospace,SFMono-Regular,\'SF Mono\',Menlo,Consolas,monospace" font-size="12" letter-spacing=".12em" fill="#ffffff" opacity=".85">SOLAR SYSTEM · @{login_upper}</text>'
        f'<text x="856" y="504" font-family="ui-monospace,SFMono-Regular,\'SF Mono\',Menlo,Consolas,monospace" font-size="11" fill="#ffffff" opacity=".75" text-anchor="end">planets = repositories · moons = activity · comets = recent pushes</text>'
        f'</g></svg>'
    )
    return svg


# ── Solar About & Solar Card SVG generators ──────────────────────────────
def _twinkle_stars(w: int, h_px: int, count: int = 36, seed: int = 99) -> str:
    """Deterministic twinkling starfield matching solar-about.svg / solar-card.svg."""
    rng = random.Random(seed)
    stars = []
    for idx in range(count):
        sx = rng.randint(10, w - 5)
        sy = rng.randint(5, h_px + 40)
        sr = rng.uniform(0.4, 1.7)
        so = rng.uniform(0.21, 0.80)
        if idx % 6 == 0:
            delay = rng.uniform(0.2, 2.9)
            stars.append(
                f'<circle cx="{sx}" cy="{sy}" r="{sr:.1f}" fill="#ffffff" opacity="{so:.2f}" '
                f'class="tw" style="animation-delay:{delay:.1f}s"/>'
            )
        else:
            stars.append(f'<circle cx="{sx}" cy="{sy}" r="{sr:.1f}" fill="#ffffff" opacity="{so:.2f}"/>')
    return "".join(stars)


def generate_solar_about(data: dict[str, Any]) -> str:
    """Generate THE SUN profile card matching solar-about.svg."""
    W, H = 880, 256
    name = data.get("name") or data["login"]
    real_name = os.environ.get("PROFILE_NAME", "Harshil Bhuva")
    role = os.environ.get("PROFILE_ROLE", "Security Engineer · Penetration Testing, Red Teamer")
    focus = os.environ.get("PROFILE_FOCUS", "Network Security · AI-ML · Detection Engineering")
    mantra = os.environ.get("PROFILE_MANTRA", "Build to break · break to defend · repeat 🛡️")

    stats_line = (
        f"{data['followers']} followers  ·  "
        f"{data['public_repos']} repositories  ·  "
        f"★ {data['total_stars']} stars"
    )
    aria_label = f"About {name} ({real_name}): {role}"

    avatar_uri = data.get("avatar_data_uri", "")
    if avatar_uri:
        avatar_el = (
            f'<image href="{avatar_uri}" xlink:href="{avatar_uri}" '
            f'x="720" y="66" width="124" height="124" preserveAspectRatio="xMidYMid slice" clip-path="url(#av-solar)"/>'
        )
    else:
        initials = h((data.get("login", "HB")[:2]).upper())
        avatar_el = (
            f'<circle cx="782" cy="128" r="62" fill="#0d1326"/>'
            f'<text x="782" y="137" text-anchor="middle" fill="#ffd36b" '
            f'font-family="ui-monospace,SFMono-Regular,monospace" font-size="30" font-weight="700">{initials}</text>'
        )

    sans = "-apple-system,BlinkMacSystemFont,'Segoe UI','Helvetica Neue',sans-serif"
    mono = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,monospace"
    name_el = (
        f'<text x="36" y="90" font-family="{sans}" font-size="30" font-weight="800" letter-spacing="-.02em" fill="#e6edf3">'
        f'{h(name)}'
        + (
            f'<tspan font-size="16" font-weight="500" letter-spacing="0" fill="#9aa7c7">  ·  {h(real_name)}</tspan>'
            if real_name and real_name.lower() != name.lower()
            else ""
        )
        + '</text>'
    )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{h(aria_label)}">'
        f'<style>.tw{{animation:tw 3s ease-in-out infinite}}@keyframes tw{{50%{{opacity:.1}}}}'
        f'@media (prefers-reduced-motion: reduce){{*{{animation:none!important}}}}</style>'
        f'<defs>'
        f'<linearGradient id="space" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="#0b1026"/><stop offset="1" stop-color="#05070f"/></linearGradient>'
        f'<clipPath id="sky"><rect width="{W}" height="{H}" rx="18"/></clipPath>'
        f'<clipPath id="av-solar"><circle cx="782" cy="128" r="62"/></clipPath>'
        f'</defs>'
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="18" fill="url(#space)"/>'
        f'<g clip-path="url(#sky)">{_twinkle_stars(W, H, 36, seed=99)}</g>'
        f'<text x="36" y="46" font-family="{mono}" font-size="12" font-weight="700" letter-spacing=".18em" fill="#ffd36b">THE SUN</text>'
        f'{name_el}'
        f'{avatar_el}'
        f'<circle cx="782" cy="128" r="64" fill="none" stroke="#ffd36b" stroke-width="4"/>'
        f'<text x="36" y="124" font-family="{sans}" font-size="16" font-weight="600" fill="#e6edf3" fill-opacity=".90">{h(role)}</text>'
        f'<text x="36" y="152" font-family="{sans}" font-size="14" fill="#9aa7c7">{h(focus)}</text>'
        f'<text x="36" y="180" font-family="{sans}" font-size="14" font-style="italic" fill="#e6edf3" fill-opacity=".75">{h(mantra)}</text>'
        f'<text x="36" y="222" font-family="{mono}" font-size="13" fill="#9aa7c7">{h(stats_line)}</text>'
        f'</svg>'
    )


def _load_loadout_assets() -> dict[str, str]:
    """Load cached loadout assets and refresh live TryHackMe badge when reachable."""
    cache_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "loadout_assets.json")
    assets: dict[str, str] = {}
    if os.path.exists(cache_path):
        with open(cache_path, encoding="utf-8") as f:
            assets = json.load(f)

    try:
        req = urllib.request.Request(
            "https://tryhackme-badges.s3.amazonaws.com/COMMANDER.png",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read()
            if raw[:8] == b"\x89PNG\r\n\x1a\n":
                assets["thm_badge"] = "data:image/png;base64," + base64.b64encode(raw).decode("ascii")
    except Exception:
        pass
    return assets


def _fetch_thm_skills_matrix() -> list[tuple[str, str, float]]:
    """Fetch TryHackMe skills matrix if reachable, falling back to measured profile values."""
    defaults = [
        ("Security", "Operations", 0.58),
        ("Incident", "Response", 0.19),
        ("Malware", "Analysis", 0.38),
        ("Penetration", "Testing", 0.50),
        ("Exploitation", "", 0.48),
        ("Red", "Teaming", 0.52),
    ]
    try:
        req = urllib.request.Request(
            "https://tryhackme.com/api/v2/public-profile/skills-matrix?username=COMMANDER",
            headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            data = payload.get("data") if isinstance(payload, dict) else None
            if isinstance(data, dict):
                key_map = [
                    ("Security", "Operations", "securityOperations"),
                    ("Incident", "Response", "incidentResponse"),
                    ("Malware", "Analysis", "malwareAnalysis"),
                    ("Penetration", "Testing", "penetrationTesting"),
                    ("Exploitation", "", "exploitation"),
                    ("Red", "Teaming", "redTeaming"),
                ]
                updated = []
                for l1, l2, k in key_map:
                    val = float(data.get(k, 0))
                    if val > 1.0:
                        val = min(1.0, val / 100.0)
                    updated.append((l1, l2, max(0.08, val)))
                if any(v > 0.1 for _, _, v in updated):
                    return updated
    except Exception:
        pass
    return defaults


def _render_skills_matrix(cx: float, cy: float, r: float, mono: str) -> str:
    """Render TryHackMe 6-axis Skills Matrix radar chart in Solar System theme."""
    axes = _fetch_thm_skills_matrix()
    parts = [
        f'<text x="{cx:.0f}" y="42" text-anchor="middle" font-family="{mono}" '
        f'font-size="11" font-weight="700" letter-spacing=".16em" fill="#ffd36b">SKILLS MATRIX</text>'
    ]
    for scale, op in [(1.0, "0.28"), (0.5, "0.14")]:
        pts = []
        for idx in range(6):
            ang = math.radians(-90 + idx * 60)
            pts.append(f"{cx + r * scale * math.cos(ang):.1f},{cy + r * scale * math.sin(ang):.1f}")
        parts.append(f'<polygon points="{" ".join(pts)}" fill="none" stroke="#9aa7c7" stroke-opacity="{op}" stroke-width="1"/>')

    for idx in range(6):
        ang = math.radians(-90 + idx * 60)
        x2 = cx + r * math.cos(ang)
        y2 = cy + r * math.sin(ang)
        parts.append(
            f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="#9aa7c7" stroke-opacity="0.28" stroke-width="1" stroke-dasharray="3 3"/>'
        )

    data_pts = []
    dots = []
    for idx, (l1, l2, ratio) in enumerate(axes):
        ang = math.radians(-90 + idx * 60)
        px = cx + r * ratio * math.cos(ang)
        py = cy + r * ratio * math.sin(ang)
        data_pts.append(f"{px:.1f},{py:.1f}")
        dots.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3" fill="#ffd36b"/>')

        lr = r + 18
        lx = cx + lr * math.cos(ang)
        ly = cy + lr * math.sin(ang)
        anchor = "middle"
        if math.cos(ang) > 0.2:
            anchor = "start"
        elif math.cos(ang) < -0.2:
            anchor = "end"
        if l2:
            parts.append(
                f'<text x="{lx:.1f}" y="{ly - 4:.1f}" text-anchor="{anchor}" font-family="{mono}" '
                f'font-size="9.5" fill="#9aa7c7">{h(l1)}<tspan x="{lx:.1f}" dy="11">{h(l2)}</tspan></text>'
            )
        else:
            parts.append(
                f'<text x="{lx:.1f}" y="{ly + 3:.1f}" text-anchor="{anchor}" font-family="{mono}" '
                f'font-size="9.5" fill="#9aa7c7">{h(l1)}</text>'
            )

    parts.append(
        f'<polygon points="{" ".join(data_pts)}" fill="#79c0ff" fill-opacity="0.24" '
        f'stroke="#ffd36b" stroke-width="2" stroke-linejoin="round"/>'
    )
    parts.extend(dots)
    return "".join(parts)


def generate_solar_button(label: str, icon_svg: str, seed: int = 201) -> str:
    """Generate a Solar-themed pill button SVG for profile/email links."""
    W, H = 210, 44
    sans = "-apple-system,BlinkMacSystemFont,'Segoe UI','Helvetica Neue',sans-serif"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{h(label)}">'
        f'<defs>'
        f'<linearGradient id="space" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="#0b1026"/><stop offset="1" stop-color="#05070f"/></linearGradient>'
        f'<clipPath id="sky"><rect width="{W}" height="{H}" rx="12"/></clipPath>'
        f'</defs>'
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="12" fill="url(#space)"/>'
        f'<g clip-path="url(#sky)">{_twinkle_stars(W, H, 8, seed=seed)}</g>'
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" fill="none" stroke="#ffd36b" stroke-opacity="0.32" stroke-width="1"/>'
        f'{icon_svg}'
        f'<text x="116" y="27" text-anchor="middle" font-family="{sans}" font-size="13.5" font-weight="700" fill="#e6edf3">{h(label)}</text>'
        f'</svg>'
    )


def generate_solar_loadout() -> str:
    """Generate unified Solar-themed TryHackMe badges, Skills Matrix, and Skills & Tools SVG."""
    W, H = 880, 600
    assets = _load_loadout_assets()
    sans = "-apple-system,BlinkMacSystemFont,'Segoe UI','Helvetica Neue',sans-serif"
    mono = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,monospace"

    thm_el = ""
    if "thm_badge" in assets:
        uri = assets["thm_badge"]
        thm_el = (
            f'<a href="https://tryhackme.com/p/COMMANDER" target="_blank">'
            f'<image href="{uri}" x="108" y="92" width="330" height="88" preserveAspectRatio="xMidYMid meet"/>'
            f'</a>'
        )

    badges = [
        ("streak90", "https://tryhackme.com/COMMANDER/badges/90-day-streak?utm_campaign=social_share&amp;utm_medium=social&amp;utm_content=badge&amp;utm_source=copy&amp;sharerId=6725fe52cf0dbd27420aa137"),
        ("netfund", "https://tryhackme.com/COMMANDER/badges/network-fundamentals?utm_campaign=social_share&amp;utm_medium=social&amp;utm_content=badge&amp;utm_source=copy&amp;sharerId=6725fe52cf0dbd27420aa137"),
        ("diamond", "https://tryhackme.com/COMMANDER/badges/diamond-league?utm_campaign=social_share&amp;utm_medium=social&amp;utm_content=badge&amp;utm_source=copy&amp;sharerId=6725fe52cf0dbd27420aa137"),
        ("sqlslayer", "https://tryhackme.com/COMMANDER/badges/sql-slayer?utm_campaign=social_share&amp;utm_medium=social&amp;utm_content=badge&amp;utm_source=copy&amp;sharerId=6725fe52cf0dbd27420aa137"),
        ("owasp10", "https://tryhackme.com/COMMANDER/badges/owasp-10?utm_campaign=social_share&amp;utm_medium=social&amp;utm_content=badge&amp;utm_source=copy&amp;share_date=2026-12-13&amp;sharerId=6725fe52cf0dbd27420aa137"),
        ("aoc5sidequest1", "https://tryhackme.com/COMMANDER/badges/aoc5sidequest1?utm_campaign=social_share&amp;utm_medium=social&amp;utm_content=badge&amp;utm_source=copy&amp;share_date=2026-12-13&amp;sharerId=6725fe52cf0dbd27420aa137"),
    ]
    badge_els = []
    for idx, (key, badge_url) in enumerate(badges):
        if key not in assets:
            continue
        bx = 58 + idx * 74
        uri = assets[key]
        badge_els.append(
            f'<a href="{badge_url}" target="_blank">'
            f'<image href="{uri}" x="{bx}" y="202" width="60" height="60" preserveAspectRatio="xMidYMid meet"/>'
            f'</a>'
        )

    matrix_el = _render_skills_matrix(692.0, 166.0, 72.0, mono)

    categories = [
        ("CYBERSECURITY", [
            "linux", "kalilinux", "tryhackme", "burpsuite", "wireshark",
            "nmap", "shodan", "john", "hydra", "gobuster",
        ]),
        ("AI / ML & LANGUAGES", [
            "pytorch", "jupyter", "python", "rust", "typescript",
            "javascript", "bash",
        ]),
        ("WEB, CLOUD & TOOLS", [
            "fastapi", "flask", "react", "tailwindcss", "html5", "css3",
            "firebase", "flutter", "docker", "git", "vscode", "figma",
        ]),
    ]
    skill_els = []
    step = 56
    for c_idx, (cat_label, cat_keys) in enumerate(categories):
        keys = [k for k in cat_keys if k in assets]
        label_y = 354 + c_idx * 80
        py = label_y + 12
        skill_els.append(
            f'<text x="440" y="{label_y}" text-anchor="middle" font-family="{mono}" '
            f'font-size="10.5" font-weight="600" letter-spacing=".14em" fill="#9aa7c7">{h(cat_label)}</text>'
        )
        row_w = len(keys) * 44 + max(0, len(keys) - 1) * (step - 44)
        start_x = (W - row_w) // 2
        for i, key in enumerate(keys):
            px = start_x + i * step
            uri = assets[key]
            skill_els.append(
                f'<rect x="{px}" y="{py}" width="44" height="44" rx="10" fill="#0d1326" fill-opacity="0.78" '
                f'stroke="#ffd36b" stroke-opacity="0.20" stroke-width="1"/>'
                f'<image href="{uri}" x="{px + 8}" y="{py + 8}" width="28" height="28" preserveAspectRatio="xMidYMid meet"/>'
            )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="TryHackMe COMMANDER Badges and Skills &amp; Tools">'
        f'<style>.tw{{animation:tw 3s ease-in-out infinite}}@keyframes tw{{50%{{opacity:.1}}}}'
        f'@media (prefers-reduced-motion: reduce){{*{{animation:none!important}}}}</style>'
        f'<defs>'
        f'<linearGradient id="space" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="#0b1026"/><stop offset="1" stop-color="#05070f"/></linearGradient>'
        f'<clipPath id="sky"><rect width="{W}" height="{H}" rx="18"/></clipPath>'
        f'</defs>'
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="18" fill="url(#space)"/>'
        f'<g clip-path="url(#sky)">{_twinkle_stars(W, H, 42, seed=77)}</g>'
        f'<text x="36" y="42" font-family="{mono}" font-size="12" font-weight="700" letter-spacing=".18em" fill="#ffd36b">SOLAR SYSTEM // OPERATOR LOADOUT</text>'
        f'<text x="36" y="72" font-family="{sans}" font-size="22" font-weight="800" letter-spacing="-.02em" fill="#e6edf3">TryHackMe &amp; Arsenal</text>'
        f'{thm_el}'
        f'{"".join(badge_els)}'
        f'{matrix_el}'
        f'<line x1="36" y1="298" x2="844" y2="298" stroke="#ffd36b" stroke-opacity="0.16" stroke-width="1"/>'
        f'<text x="440" y="328" text-anchor="middle" font-family="{mono}" font-size="12" font-weight="700" letter-spacing=".18em" fill="#ffd36b">SKILLS &amp; TOOLS</text>'
        f'{"".join(skill_els)}'
        f'</svg>'
    )


def _embed_svg_section(
    raw_svg: str,
    x: int,
    y: int,
    w: int,
    h_px: int,
    prefix: str,
    strip_bg: bool = True,
) -> str:
    """Embed a generated SVG into a unified canvas with prefixed IDs and optional background stripping."""
    vb_match = re.search(r'viewBox="([^"]+)"', raw_svg)
    vb = vb_match.group(1) if vb_match else f"0 0 {w} {h_px}"

    start = raw_svg.find(">")
    end = raw_svg.rfind("</svg>")
    body = raw_svg[start + 1 : end] if (start != -1 and end != -1) else raw_svg

    ids = set(re.findall(r'\bid="([^"]+)"', body))
    for old_id in sorted(ids, key=len, reverse=True):
        new_id = f"{prefix}_{old_id}"
        body = body.replace(f'id="{old_id}"', f'id="{new_id}"')
        body = body.replace(f"url(#{old_id})", f"url(#{new_id})")
        body = body.replace(f'href="#{old_id}"', f'href="#{new_id}"')

    if strip_bg:
        body = re.sub(r'<rect[^>]*fill="url\(#[^)]+\)"[^>]*/>', "", body, count=1)
        body = re.sub(r'<rect[^>]*width="(?:880|1200)"[^>]*fill="#05070f"[^>]*/>', "", body, count=1)
        body = re.sub(r'<rect x="1" y="1" width="1198" height="618"[^>]*/>', "", body)
        body = re.sub(r'<g clip-path="url\(#[^)]*sky\)">.*?</g>', "", body, count=1, flags=re.DOTALL)
        body = re.sub(r'<circle cx="\d+" cy="\d+" r="[\d.]+" fill="#fff" opacity="[\d.]+"/>', "", body)

    return f'<svg x="{x}" y="{y}" width="{w}" height="{h_px}" viewBox="{vb}">{body}</svg>'


def generate_solar_profile(
    about_svg: str,
    orbits_svg: str,
    card_svgs: list[str],
    city_svg: str | None,
    loadout_svg: str,
) -> str:
    """Combine all Solar System SVGs into one unified SVG with dynamic height for pinned moons."""
    W = 880
    sections: list[str] = []
    dividers: list[int] = []
    y = 0

    # 1. Solar About (880 x 256)
    sections.append(_embed_svg_section(about_svg, 0, y, W, 256, "about", strip_bg=True))
    y += 256
    dividers.append(y)

    # 2. Solar Orbits (880 x 520)
    y += 8
    sections.append(_embed_svg_section(orbits_svg, 0, y, W, 520, "orbits", strip_bg=True))
    y += 520

    # 3. Pinned Project Moons (dynamic rows of 2)
    if card_svgs:
        dividers.append(y + 8)
        y += 24
        card_w, card_h = 414, 196
        gap_x, gap_y = 16, 16
        rows = [card_svgs[i : i + 2] for i in range(0, len(card_svgs), 2)]
        for r_idx, row_cards in enumerate(rows):
            row_w = len(row_cards) * card_w + (len(row_cards) - 1) * gap_x
            start_x = (W - row_w) // 2
            cy = y + r_idx * (card_h + gap_y)
            for c_idx, c_svg in enumerate(row_cards):
                cx = start_x + c_idx * (card_w + gap_x)
                idx = r_idx * 2 + c_idx + 1
                sections.append(
                    f'<rect x="{cx}" y="{cy}" width="{card_w}" height="{card_h}" rx="15" '
                    f'fill="none" stroke="#ffd36b" stroke-opacity="0.22" stroke-width="1"/>'
                )
                sections.append(_embed_svg_section(c_svg, cx, cy, card_w, card_h, f"moon{idx}", strip_bg=False))
        y += len(rows) * card_h + (len(rows) - 1) * gap_y + 20

    # 4. Contribution City (1200x620 -> 880x455)
    if city_svg:
        dividers.append(y + 8)
        y += 16
        sections.append(_embed_svg_section(city_svg, 0, y, W, 455, "city", strip_bg=True))
        y += 455

    # 5. Solar Loadout (880 x 600)
    dividers.append(y + 8)
    y += 16
    sections.append(_embed_svg_section(loadout_svg, 0, y, W, 600, "loadout", strip_bg=True))
    y += 600

    H = y
    divider_els = "".join(
        f'<line x1="36" y1="{dy}" x2="{W - 36}" y2="{dy}" stroke="#ffd36b" stroke-opacity="0.16" stroke-width="1"/>'
        for dy in dividers
    )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="COMMANDER — Solar System Profile">'
        f'<style>.tw{{animation:tw 3s ease-in-out infinite}}@keyframes tw{{50%{{opacity:.1}}}}'
        f'@media (prefers-reduced-motion: reduce){{*{{animation:none!important}}}}</style>'
        f'<defs>'
        f'<linearGradient id="space" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="#0b1026"/><stop offset="1" stop-color="#05070f"/></linearGradient>'
        f'<clipPath id="sky"><rect width="{W}" height="{H}" rx="18"/></clipPath>'
        f'</defs>'
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="18" fill="url(#space)"/>'
        f'<g clip-path="url(#sky)">{_twinkle_stars(W, H, max(120, H // 14), seed=42)}</g>'
        f'{divider_els}'
        f'{"".join(sections)}'
        f'</svg>'
    )


def generate_solar_card(repo: dict[str, Any], idx: int, lang_colors: dict[str, str]) -> str:
    """Generate a MOON 0{idx} pinned project card matching solar-card.svg."""
    W, H = 430, 204
    rname = repo.get("name", "Repository")
    desc = (repo.get("description") or "No description provided.").strip()
    lines = textwrap.wrap(desc, width=42)
    if len(lines) > 2:
        lines = [lines[0], lines[1][:39].rstrip() + "..."]
    elif not lines:
        lines = [""]

    stars = repo.get("stargazerCount", 0)
    forks = repo.get("forkCount", 0)
    plang = (repo.get("primaryLanguage") or {}).get("name") or "Code"
    pcolor = (repo.get("primaryLanguage") or {}).get("color") or lang_colors.get(plang, "#6ea4c7")
    icon_fill = "#1f2328" if _is_light_hex(pcolor) else "#ffffff"
    sym_id, sym_path = LANG_SYMBOLS.get(plang.lower(), LANG_SYMBOLS["default"])

    stats_str = f"★ {stars}   ⑂ {forks}"
    badge_x = 30 + len(stats_str) * 7.6 + 16
    icon_x = badge_x + 2.9
    lang_text_x = badge_x + 23.5

    desc_svg = f'<text x="30" y="114" font-family="-apple-system,BlinkMacSystemFont,\'Segoe UI\',\'Helvetica Neue\',sans-serif" font-size="13.5" fill="#e6edf3" fill-opacity=".8">{h(lines[0])}</text>'
    if len(lines) > 1:
        desc_svg += f'<text x="30" y="133" font-family="-apple-system,BlinkMacSystemFont,\'Segoe UI\',\'Helvetica Neue\',sans-serif" font-size="13.5" fill="#e6edf3" fill-opacity=".8">{h(lines[1])}</text>'

    aria_label = f"{rname}: {desc}"

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{h(aria_label)}">'
        f'<style>'
        f'.tw{{animation:tw 3s ease-in-out infinite}}@keyframes tw{{50%{{opacity:.1}}}}'
        f'.orbit{{animation:ob 8s ease-in-out infinite}}@keyframes ob{{50%{{transform:rotate(-8deg)}}}}'
        f'@media (prefers-reduced-motion: reduce){{*{{animation:none!important}}}}'
        f'</style>'
        f'<defs><symbol id="{sym_id}" viewBox="0 0 24 24">{sym_path}</symbol></defs>'
        f'<defs>'
        f'<linearGradient id="space" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="#0b1026"/><stop offset="1" stop-color="#05070f"/></linearGradient>'
        f'<clipPath id="sky"><rect width="{W}" height="{H}" rx="18"/></clipPath>'
        f'</defs>'
        f'<rect x="0" y="0" width="{W}" height="{H}" rx="18" fill="url(#space)"/>'
        f'<g clip-path="url(#sky)">{_twinkle_stars(W, H, 28, seed=100 + idx)}</g>'
        f'<text x="30" y="48" font-family="ui-monospace,SFMono-Regular,\'SF Mono\',Menlo,Consolas,monospace" font-size="12" font-weight="700" letter-spacing=".18em" fill="#ffd36b">MOON {idx:02d}</text>'
        f'<g class="orbit" style="transform-origin:370px 46px">'
        f'<circle cx="370" cy="46" r="9.0" fill="{pcolor}"/>'
        f'<ellipse cx="370" cy="46" rx="15.3" ry="4.0" fill="none" stroke="rgba(255,255,255,.45)"/>'
        f'</g>'
        f'<text x="30" y="88" font-family="ui-monospace,SFMono-Regular,\'SF Mono\',Menlo,Consolas,monospace" font-size="17" font-weight="800" fill="#e6edf3">{h(rname)}</text>'
        f'{desc_svg}'
        f'<text x="30" y="172" font-family="ui-monospace,SFMono-Regular,\'SF Mono\',Menlo,Consolas,monospace" font-size="12.5" font-weight="700" fill="#9aa7c7" xml:space="preserve">{h(stats_str)}</text>'
        f'<rect x="{badge_x:.1f}" y="159" width="17" height="17" rx="3.7" fill="{pcolor}"/>'
        f'<use href="#{sym_id}" x="{icon_x:.1f}" y="161.9" width="11.2" height="11.2" fill="{icon_fill}"/>'
        f'<text x="{lang_text_x:.1f}" y="172" font-family="ui-monospace,SFMono-Regular,\'SF Mono\',Menlo,Consolas,monospace" font-size="12.5" font-weight="700" fill="#9aa7c7">{h(plang)}</text>'
        f'</svg>'
    )


def update_readme_cards(card_repos: list[dict[str, Any]]) -> None:
    """Update the linked pinned-repo card grid in README.md between markers."""
    readme_path = os.path.join(os.path.dirname(ASSETS), "README.md")
    if not os.path.exists(readme_path):
        return
    with open(readme_path, "r", encoding="utf-8") as f:
        content = f.read()

    start_marker = "<!-- SOLAR_CARDS_START -->"
    end_marker = "<!-- SOLAR_CARDS_END -->"
    if start_marker not in content or end_marker not in content:
        return

    rows = []
    for i in range(0, len(card_repos), 2):
        links = []
        for j in range(2):
            idx = i + j
            if idx < len(card_repos):
                repo = card_repos[idx]
                url = repo.get("url") or f"https://github.com/{USERNAME}/{repo['name']}"
                links.append(
                    f'<a href="{h(url)}">'
                    f'<img src="assets/solar-card-{idx + 1}.svg" alt="{h(repo["name"])}" width="49%"/>'
                    f'</a>'
                )
        rows.append('<p align="center">\n  ' + "&nbsp;\n  ".join(links) + "\n</p>")

    grid_html = f'{start_marker}\n' + "\n".join(rows) + f'\n{end_marker}'
    pattern = re.compile(re.escape(start_marker) + r".*?" + re.escape(end_marker), re.DOTALL)
    new_content = pattern.sub(grid_html, content, count=1)
    if new_content != content:
        with open(readme_path, "w", encoding="utf-8") as f:
            f.write(new_content)
        print("    Updated README.md pinned-repo card links")


# ── Main ─────────────────────────────────────────────────────────────────
def main() -> None:
    os.makedirs(ASSETS, exist_ok=True)

    print(f"[*] Fetching live GitHub data for {USERNAME}...")
    try:
        data = fetch_profile()
    except urllib.error.HTTPError as e:
        print(f"[!] GitHub API error: {e.code} {e.reason}", file=sys.stderr)
        if e.code == 401:
            print("    Set GITHUB_TOKEN for authenticated access.", file=sys.stderr)
        elif e.code == 403:
            print("    Rate limited. Set GITHUB_TOKEN to raise the limit.", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"[!] Failed to fetch data: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"    Name: {data['name']}")
    print(f"    Public repos: {data['public_repos']}")
    print(f"    Total contributions: {data['total_contributions']}")
    print(f"    Languages: {', '.join(l for l, _ in data['languages'][:5])}")
    print(f"    Busiest day: {data['busiest_day'][0]} ({data['busiest_day'][1]} commits)")
    print(f"    Active days: {data['active_days']}")
    print(f"    Pinned repos: {', '.join(p['name'] for p in data['pinned'])}")
    if data["recent_repo"]:
        print(f"    Latest push: {data['recent_repo']['name']}")

    # 1. Solar Orbits (public repos in orbit)
    print("\n[*] Generating Solar Orbits SVG...")
    solar_svg = generate_solar_orbits(data)
    solar_path = os.path.join(ASSETS, "solar-orbits.svg")
    with open(solar_path, "w", encoding="utf-8") as f:
        f.write(solar_svg)
    print(f"    Wrote {solar_path} ({len(solar_svg)} bytes)")

    # 2. Solar About (THE SUN card)
    print("[*] Generating Solar About SVG...")
    about_svg = generate_solar_about(data)
    about_path = os.path.join(ASSETS, "solar-about.svg")
    with open(about_path, "w", encoding="utf-8") as f:
        f.write(about_svg)
    print(f"    Wrote {about_path} ({len(about_svg)} bytes)")

    # 3. Solar Cards (pinned repos, fallback to top non-profile repos)
    login_lower = data["login"].lower()
    card_repos = list(data["pinned"])
    if not card_repos:
        card_repos = [r for r in data["repos"] if r["name"].lower() != login_lower][:4]
    card_repos = card_repos[:6]

    # Remove stale solar-card-*.svg beyond current count
    for old_idx in range(len(card_repos) + 1, 7):
        stale = os.path.join(ASSETS, f"solar-card-{old_idx}.svg")
        if os.path.exists(stale):
            os.remove(stale)

    card_svgs: list[str] = []
    for idx, repo in enumerate(card_repos, start=1):
        card_svg = generate_solar_card(repo, idx, data.get("lang_colors", LANG_COLORS))
        card_svgs.append(card_svg)
        card_path = os.path.join(ASSETS, f"solar-card-{idx}.svg")
        with open(card_path, "w", encoding="utf-8") as f:
            f.write(card_svg)
        print(f"    Wrote {card_path} ({len(card_svg)} bytes) -> {repo['name']}")

    update_readme_cards(card_repos)

    # 4. Contribution City (Solar System theme)
    city_svg: str | None = None
    if data["contributions"]:
        print("[*] Generating Contribution City SVG (Solar theme)...")
        city_svg = generate_contribution_city(data)
        city_path = os.path.join(ASSETS, "contribution-city.svg")
        with open(city_path, "w", encoding="utf-8") as f:
            f.write(city_svg)
        print(f"    Wrote {city_path} ({len(city_svg)} bytes)")

    # 5. Solar Loadout (TryHackMe badges & Skills)
    print("[*] Generating Solar Loadout SVG...")
    loadout_svg = generate_solar_loadout()
    loadout_path = os.path.join(ASSETS, "solar-loadout.svg")
    with open(loadout_path, "w", encoding="utf-8") as f:
        f.write(loadout_svg)
    print(f"    Wrote {loadout_path} ({len(loadout_svg)} bytes)")

    # 6. Unified Solar Profile SVG (dynamic height for pinned moons)
    print("[*] Generating Unified Solar Profile SVG...")
    profile_svg = generate_solar_profile(about_svg, solar_svg, card_svgs, city_svg, loadout_svg)
    profile_path = os.path.join(ASSETS, "solar-profile.svg")
    with open(profile_path, "w", encoding="utf-8") as f:
        f.write(profile_svg)
    print(f"    Wrote {profile_path} ({len(profile_svg)} bytes)")

    # 7. Solar-themed Profile & Email Buttons
    loadout_assets = _load_loadout_assets()
    btn_specs = [
        ("btn-linkedin.svg", "LinkedIn", f'<image href="{loadout_assets.get("linkedin", "")}" x="24" y="11" width="22" height="22"/>', 201),
        ("btn-tryhackme.svg", "TryHackMe", f'<image href="{loadout_assets.get("tryhackme", "")}" x="24" y="11" width="22" height="22"/>', 202),
        ("btn-email.svg", "Email Me", '<rect x="24" y="14" width="22" height="16" rx="3" fill="none" stroke="#ffd36b" stroke-width="1.8"/><path d="M25 16l10 7 10-7" fill="none" stroke="#ffd36b" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>', 203),
    ]
    for b_file, b_label, b_icon, b_seed in btn_specs:
        b_svg = generate_solar_button(b_label, b_icon, b_seed)
        b_path = os.path.join(ASSETS, b_file)
        with open(b_path, "w", encoding="utf-8") as f:
            f.write(b_svg)
        print(f"    Wrote {b_path} ({len(b_svg)} bytes)")

    print("\n[✓] Done! All Solar System SVGs generated with live data.")


if __name__ == "__main__":
    main()
