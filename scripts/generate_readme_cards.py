"""Generate the SVG cards embedded in README.md."""

from __future__ import annotations

import html
import json
import os
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


API_URL = "https://api.github.com"
ROOT = Path(__file__).resolve().parents[1]
ASSETS_DIR = ROOT / "assets"
CARD_WIDTH = 520
CARD_HEIGHT = 240
BAR_WIDTH = 250
LANGUAGE_COLORS = (
    "#7aa2f7",
    "#7dcfff",
    "#bb9af7",
    "#9ece6a",
    "#e0af68",
    "#f7768e",
)
STAT_ACCENTS = ("#e0af68", "#7aa2f7", "#9ece6a", "#bb9af7")


def github_get(url: str, token: str) -> Any:
    request = Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "readme-card-generator",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except (HTTPError, URLError, TimeoutError) as error:
        raise RuntimeError(f"GitHub API request failed for {url}: {error}") from error


def get_repositories(username: str, token: str) -> list[dict[str, Any]]:
    repositories: list[dict[str, Any]] = []
    page = 1
    while True:
        result = github_get(
            f"{API_URL}/users/{username}/repos?per_page=100&page={page}", token
        )
        if not isinstance(result, list):
            raise RuntimeError("GitHub API returned an invalid repository list")
        repositories.extend(result)
        if len(result) < 100:
            return repositories
        page += 1


def language_totals(
    repositories: list[dict[str, Any]], token: str
) -> Counter[str]:
    totals: Counter[str] = Counter()
    for repository in repositories:
        if repository.get("fork") or repository.get("archived"):
            continue
        languages_url = repository.get("languages_url")
        if not isinstance(languages_url, str):
            continue
        languages = github_get(languages_url, token)
        if not isinstance(languages, dict):
            raise RuntimeError("GitHub API returned invalid language data")
        for language, bytes_count in languages.items():
            if isinstance(language, str) and isinstance(bytes_count, int):
                totals[language] += bytes_count
    return totals


def xml_text(value: object) -> str:
    return html.escape(str(value), quote=True)


def _card_shell(title: str, subtitle: str) -> list[str]:
    """Return the shared Tokyo Night SVG card header and styles."""
    return [
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{CARD_WIDTH}' height='{CARD_HEIGHT}'>",
        "<defs>",
        "<style>",
        ".title{font:700 15px 'JetBrains Mono', 'Fira Code', 'Consolas', monospace;fill:#7aa2f7}",
        ".sub{font:500 12px 'JetBrains Mono', 'Fira Code', 'Consolas', monospace;fill:#565f89}",
        ".label{font:500 13px 'JetBrains Mono', 'Fira Code', 'Consolas', monospace;fill:#a9b1d6}",
        ".value{font:700 14px 'JetBrains Mono', 'Fira Code', 'Consolas', monospace;fill:#7dcfff}",
        ".percent{font:600 12px 'JetBrains Mono', 'Fira Code', 'Consolas', monospace;fill:#c0caf5}",
        "</style>",
        "</defs>",
        f"<rect x='0.5' y='0.5' width='{CARD_WIDTH - 1}' height='{CARD_HEIGHT - 1}' rx='12' fill='#1a1b26' stroke='#292e42'/>",
        "<circle cx='22' cy='24' r='5' fill='#f7768e'/>",
        "<circle cx='38' cy='24' r='5' fill='#e0af68'/>",
        "<circle cx='54' cy='24' r='5' fill='#9ece6a'/>",
        f"<text x='72' y='29' class='title'>{xml_text(title)}</text>",
        f"<text x='{CARD_WIDTH - 22}' y='29' text-anchor='end' class='sub'>{xml_text(subtitle)}</text>",
        f"<line x1='20' y1='46' x2='{CARD_WIDTH - 20}' y2='46' stroke='#24283b' stroke-width='1'/>",
    ]


def search_total_count(query: str, token: str) -> int:
    """Return the GitHub search total_count for an issue/PR query."""
    result = github_get(
        f"{API_URL}/search/issues?q={quote(query)}&per_page=1", token
    )
    if not isinstance(result, dict) or not isinstance(result.get("total_count"), int):
        raise RuntimeError(f"GitHub API returned invalid search count for {query}")
    return result["total_count"]


def stats_svg(
    username: str,
    user: dict[str, Any],
    repositories: list[dict[str, Any]],
    pr_count: int = 0,
    issue_count: int = 0,
) -> str:
    stars = sum(
        repository.get("stargazers_count", 0)
        for repository in repositories
        if isinstance(repository.get("stargazers_count"), int)
    )
    values = (
        ("Total Stars", stars),
        ("Public Repos", user.get("public_repos", 0)),
        ("Total PRs", pr_count),
        ("Total Issues", issue_count),
    )
    lines = _card_shell(f"~/{username}/stats", "github.api")
    for index, (label, value) in enumerate(values):
        y = 82 + index * 38
        accent = STAT_ACCENTS[index % len(STAT_ACCENTS)]
        lines.extend(
            (
                f"<rect x='22' y='{y - 14}' width='{CARD_WIDTH - 44}' height='28' rx='6' fill='#24283b' fill-opacity='0.45'/>",
                f"<circle cx='36' cy='{y}' r='4' fill='{accent}'/>",
                f"<text x='50' y='{y + 4}' class='label'>{label}</text>",
                f"<text x='{CARD_WIDTH - 34}' y='{y + 5}' text-anchor='end' class='value'>{xml_text(value)}</text>",
            )
        )
    lines.extend(("</svg>", ""))
    return "\n".join(lines)


def languages_svg(totals: Counter[str]) -> str:
    top_languages = totals.most_common(6)
    total_bytes = sum(totals.values()) or 1
    lines = _card_shell("~/languages", "top-6")
    for index, (language, bytes_count) in enumerate(top_languages):
        percentage = bytes_count / total_bytes * 100
        y = 74 + index * 27
        bar_width = max(4, round(BAR_WIDTH * percentage / 100)) if percentage > 0 else 0
        color = LANGUAGE_COLORS[index % len(LANGUAGE_COLORS)]
        lines.extend(
            (
                f"<circle cx='28' cy='{y - 4}' r='4' fill='{color}'/>",
                f"<text x='40' y='{y}' class='label'>{xml_text(language)}</text>",
                f"<rect x='185' y='{y - 9}' width='{BAR_WIDTH}' height='8' rx='4' fill='#24283b'/>",
                f"<rect x='185' y='{y - 9}' width='{bar_width}' height='8' rx='4' fill='{color}'/>",
                f"<text x='{CARD_WIDTH - 22}' y='{y}' text-anchor='end' class='percent'>{percentage:.1f}%</text>",
            )
        )
    lines.extend(("</svg>", ""))
    return "\n".join(lines)


def main() -> None:
    username = os.environ.get("GITHUB_USERNAME")
    token = os.environ.get("GITHUB_TOKEN")
    if not username:
        raise RuntimeError("GITHUB_USERNAME is required")
    if not token:
        raise RuntimeError("GITHUB_TOKEN is required")

    user = github_get(f"{API_URL}/users/{username}", token)
    if not isinstance(user, dict):
        raise RuntimeError("GitHub API returned invalid user data")
    repositories = get_repositories(username, token)
    totals = language_totals(repositories, token)
    pr_count = search_total_count(f"author:{username} type:pr", token)
    issue_count = search_total_count(f"author:{username} type:issue", token)

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    (ASSETS_DIR / "readme-stats.svg").write_text(
        stats_svg(username, user, repositories, pr_count, issue_count),
        encoding="utf-8",
    )
    (ASSETS_DIR / "readme-langs.svg").write_text(
        languages_svg(totals), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
