"""Auto-update Anmolop97 profile README.md with live GitHub stats."""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

USERNAME = os.environ.get("GH_USERNAME", "Anmolop97")
README_PATH = Path(__file__).resolve().parents[2] / "README.md"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    followers {
      totalCount
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        name
        stargazerCount
        forkCount
        primaryLanguage {
          name
        }
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
            }
          }
        }
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
          }
        }
      }
    }
  }
}
"""


def fetch_graphql_stats(token: str, username: str) -> dict:
    """Fetch live profile, language, and contribution stats via GitHub GraphQL."""
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "readme-auto-updater",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL errors: {data['errors']}")
    return data["data"]["user"]


def replace_block(content: str, marker: str, replacement: str) -> str:
    """Replace content between <!-- {marker}_START --> and <!-- {marker}_END -->."""
    pattern = re.compile(
        rf"(<!--\s*{re.escape(marker)}_START\s*-->).*?(<!--\s*{re.escape(marker)}_END\s*-->)",
        re.DOTALL,
    )
    if not pattern.search(content):
        raise ValueError(f"Marker {marker} not found in README.md")
    return pattern.sub(
        lambda m: f"{m.group(1)}{replacement}{m.group(2)}",
        content,
        count=1,
    )


def update_gitskins_cache_buster(content: str, stamp: str) -> str:
    """Append or refresh &cb=YYYY-MM-DD on gitskins.com URLs to bust GitHub camo cache."""
    def _repl(match: re.Match[str]) -> str:
        url = match.group(0)
        url = re.sub(r"(?:&amp;|&)cb=[^\"&\s]+", "", url)
        return f"{url}&amp;cb={stamp}"

    return re.sub(r"https://www\.gitskins\.com/api/section/[^\"\s]+", _repl, content)


def compute_stats(user: dict) -> dict:
    """Aggregate repo, star, contribution, and top-5 language percentages."""
    repos = user["repositories"]
    nodes = repos["nodes"]

    total_repos = repos["totalCount"]
    total_stars = sum(repo["stargazerCount"] for repo in nodes)
    followers = user["followers"]["totalCount"]

    calendar = user["contributionsCollection"]["contributionCalendar"]
    total_contributions = calendar["totalContributions"]
    active_days = sum(
        1
        for week in calendar["weeks"]
        for day in week["contributionDays"]
        if day["contributionCount"] > 0
    )

    lang_bytes: dict[str, int] = {}
    repo_map: dict[str, dict] = {}
    for repo in nodes:
        repo_map[repo["name"]] = repo
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            lang_bytes[name] = lang_bytes.get(name, 0) + edge["size"]

    total_bytes = sum(lang_bytes.values()) or 1
    top_langs = sorted(lang_bytes.items(), key=lambda kv: kv[1], reverse=True)[:5]
    top_lang_pcts = [
        (name, max(1, round((size / total_bytes) * 100)))
        for name, size in top_langs
    ]

    return {
        "repos": total_repos,
        "stars": total_stars,
        "contributions": total_contributions,
        "active_days": active_days,
        "followers": followers,
        "top_langs": top_lang_pcts,
        "repo_map": repo_map,
    }


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("GITHUB_TOKEN is required.", file=sys.stderr)
        return 1

    user = fetch_graphql_stats(token, USERNAME)
    stats = compute_stats(user)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    content = README_PATH.read_text(encoding="utf-8")

    content = replace_block(
        content,
        "PUBLIC_PROOF",
        f"{stats['repos']} repositories · {stats['stars']} stars",
    )
    content = replace_block(
        content,
        "MOMENTUM",
        f"{stats['contributions']} contributions · {stats['active_days']} active days",
    )

    glance_html = (
        "\n<tr>\n"
        f'<td width="25%" align="center"><strong>{stats["repos"]}</strong><br /><sub>Repositories</sub></td>\n'
        f'<td width="25%" align="center"><strong>{stats["stars"]}</strong><br /><sub>Stars</sub></td>\n'
        f'<td width="25%" align="center"><strong>{stats["contributions"]}</strong><br /><sub>Contributions</sub></td>\n'
        f'<td width="25%" align="center"><strong>{stats["followers"]}</strong><br /><sub>Followers</sub></td>\n'
        "</tr>\n"
    )
    content = replace_block(content, "GLANCE", glance_html)

    langs_cells = "\n".join(
        f'<td width="20%" align="center"><strong>{name}</strong><br /><sub>{pct}% of public code</sub></td>'
        for name, pct in stats["top_langs"]
    )
    content = replace_block(content, "LANGS", f"\n<tr>\n{langs_cells}\n</tr>\n")

    repo_map = stats["repo_map"]
    if "My-portfolio.." in repo_map:
        r = repo_map["My-portfolio.."]
        lang = (r.get("primaryLanguage") or {}).get("name") or "JavaScript"
        content = replace_block(
            content,
            "REPO_MY_PORTFOLIO",
            f"{lang} · ⭐ {r['stargazerCount']} · 🍴 {r['forkCount']}",
        )
    for key, marker in [
        ("PISTON-STUDIO", "REPO_PISTON_STUDIO"),
        ("Coditech", "REPO_CODITECH"),
        ("Agent-Skills", "REPO_AGENT_SKILLS"),
    ]:
        if key in repo_map:
            r = repo_map[key]
            lang = (r.get("primaryLanguage") or {}).get("name") or "Code"
            content = replace_block(
                content,
                marker,
                f"{lang} · ⭐ {r['stargazerCount']}",
            )

    content = update_gitskins_cache_buster(content, today)
    README_PATH.write_text(content, encoding="utf-8")
    print(f"Updated README.md for {USERNAME} ({stats['repos']} repos, {stats['stars']} stars, {stats['contributions']} contributions).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
