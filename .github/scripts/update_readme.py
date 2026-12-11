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
    following {
      totalCount
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        stargazerCount
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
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
    """Aggregate repo, star, contribution, follower, and following counts."""
    repos = user["repositories"]
    nodes = repos["nodes"]

    return {
        "repos": repos["totalCount"],
        "stars": sum(repo["stargazerCount"] for repo in nodes),
        "contributions": user["contributionsCollection"]["contributionCalendar"]["totalContributions"],
        "followers": user["followers"]["totalCount"],
        "following": user["following"]["totalCount"],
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
        "FOLLOWERS",
        f"**{stats['followers']}** followers · **{stats['following']}** following",
    )

    signals_html = (
        f'<tr><td align="center"><b>{stats["repos"]}</b><br/><sub>repos</sub></td>'
        f'<td align="center"><b>{stats["stars"]}</b><br/><sub>stars</sub></td>'
        f'<td align="center"><b>{stats["contributions"]}</b><br/><sub>contributions</sub></td></tr>'
    )
    content = replace_block(content, "SIGNALS", signals_html)

    content = update_gitskins_cache_buster(content, today)
    README_PATH.write_text(content, encoding="utf-8")
    print(f"Updated README.md for {USERNAME} ({stats['repos']} repos, {stats['stars']} stars, {stats['contributions']} contributions).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
