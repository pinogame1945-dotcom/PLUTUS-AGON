#!/usr/bin/env python3
"""Assemble the public AGON site from verified historical snapshots.

The source activity app remains runnable at the repository root for its tests.
Published activity HTML is mounted at /activity/; data and photos retain their
original public URLs. Historical snapshots retain all existing paths and robots
metadata; annual essays receive a conservative reading-edition pass.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import shutil
from collections import Counter

if __package__:
    from .story_editorial import edit_story, load_rules
else:
    from story_editorial import edit_story, load_rules

REGIONS = (("activity", "議員活動"), ("history", "戦後国会"), ("imperial", "帝国議会"))
ARCHIVE_NAV = (
    ("", "年別ランキング", "ranking"),
    ("timeline.html", "歴史年表", "timeline"),
    ("themes.html", "テーマ別", "themes"),
    ("debates/", "政策論争史", "debates"),
    ("compare.html", "ワード比較", "compare"),
    ("stories/", "年別解説", "stories"),
    ("discovery/", "国会発掘録", "discovery"),
)


def rel_url(root: Path, page: Path, destination: str) -> str:
    rel = Path(os.path.relpath(root / destination, page.parent)).as_posix()
    if not destination or destination.endswith("/"):
        return "./" if rel == "." else rel.rstrip("/") + "/"
    return rel


def once(pattern: str, replacement: str, content: str, label: str) -> str:
    result, count = re.subn(pattern, lambda _: replacement, content, flags=re.S)
    if count != 1:
        raise ValueError(f"{label}: expected one match, got {count}")
    return result


def header(root: Path, page: Path, section: str) -> str:
    brand_current = ' aria-current="page"' if section == "home" else ""
    nav = []
    for key, label in REGIONS:
        current = ' aria-current="true"' if key == section else ""
        nav.append(f'<a href="{rel_url(root, page, key + "/")}"{current}>{label}</a>')
    return (
        f'<header class="agon-global"><div class="agon-global-inner">'
        f'<a class="agon-global-brand" href="{rel_url(root, page, "")}\"{brand_current}>PLUTUS <span>国会</span></a>'
        '<nav class="agon-global-nav" aria-label="国会サイトの主要メニュー">' + "".join(nav) + '</nav>'
        '<a class="agon-global-parent" href="https://plutus-jp.com/">PLUTUS ↗</a>'
        '</div></header>'
    )


def archive_active(relative: Path) -> str:
    if relative.name == "timeline.html" and len(relative.parts) == 1:
        return "timeline"
    if relative.name == "compare.html" and len(relative.parts) == 1:
        return "compare"
    if relative.name == "themes.html" or relative.parts[0] in ("themes", "topics"):
        return "themes"
    if relative.parts[0] in ("debates", "stories", "discovery"):
        return relative.parts[0]
    return "ranking"


def archive_nav(root: Path, page: Path, section: str) -> str:
    active = archive_active(page.relative_to(root / section))
    links = []
    for suffix, label, key in ARCHIVE_NAV:
        current = ' aria-current="page"' if key == active else ""
        href = rel_url(root, page, section + "/" + suffix)
        links.append(f'<a href="{href}"{current}>{label}</a>')
    return ('<nav class="explore-nav agon-subnav" aria-label="' +
            ("戦後国会" if section == "history" else "帝国議会") +
            'を探索"><div class="inner explore-tabs">' + "".join(links) + '</div></nav>')


def shell_css(root: Path, page: Path, html: str) -> str:
    href = rel_url(root, page, "site-shell.css")
    return once(r'</head>', f'<link rel="stylesheet" href="{href}?v=3"></head>', html, str(page))


def decorate_archive(root: Path, page: Path, section: str, html: str) -> str:
    # Keep the article, data/scripts, IDs and all source links intact.
    html = once(r'<header class="mast">.*?</header>',
                '<a class="agon-skip" href="#agon-main">本文へ</a>' + header(root, page, section), html, str(page))
    html = once(r'<nav class="explore-nav"[^>]*>.*?</nav>', archive_nav(root, page, section), html, str(page))
    html, count = re.subn(r'<main(?=\s|>)', '<main id="agon-main"', html)
    if count != 1:
        raise ValueError(f"{page}: expected one main, got {count}")
    home = rel_url(root, page, "")
    # The internal editorial review pages have their own footer inside <main>.
    # Do not modify that content. Public articles have a site footer after main.
    if html.rfind("</footer>") > html.rfind("</main>"):
        html = once(r'</footer>', f'　<a class="agon-home-return" href="{home}">国会トップ</a></footer>', html, str(page))
    return shell_css(root, page, html)


def decorate_activity(root: Path, page: Path, html: str) -> str:
    html = once(r'<html lang="ja">', '<html lang="ja" data-asset-prefix="../">', html, str(page))
    # JS/CSS and underlying datasets keep their established root-level URLs.
    html = html.replace('href="./style.css?', 'href="../style.css?')
    html = html.replace('src="./analysis.js?', 'src="../analysis.js?')
    html = html.replace('src="./app.js?', 'src="../app.js?')
    html = once(r'<header class="mast">', header(root, page, "activity") + '\n<header class="mast agon-activity-mast">', html, str(page))
    # The common brand and active tab identify the section. Retain its accessible
    # page heading, but avoid another visible masthead above the session controls.
    html = once(r'<div class="wrap top">.*?</div>',
                '<h1 class="agon-visually-hidden">国会議員活動</h1>', html, str(page))
    html = once(r'<meta name="theme-color" content="#18548a">', '<meta name="theme-color" content="#ffffff">', html, str(page))
    return shell_css(root, page, html)


def assemble(source: Path, history: Path, imperial: Path, output: Path) -> None:
    if output.exists() and any(output.iterdir()):
        raise ValueError(f"Output directory must be empty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    for name in ("app.js", "analysis.js", "style.css", ".nojekyll"):
        shutil.copy2(source / name, output / name)
    for name in ("data", "photos"):
        shutil.copytree(source / name, output / name)
    for name in ("site-shell.css", "legacy-route.js"):
        shutil.copy2(source / "portal" / name, output / name)
    homepage = output / "index.html"
    html = (source / "portal" / "index.html").read_text(encoding="utf-8")
    homepage.write_text(once(r'<!-- AGON_GLOBAL_HEADER -->', header(output, homepage, "home"), html, str(homepage)), encoding="utf-8")
    page = output / "activity" / "index.html"
    page.parent.mkdir()
    page.write_text(decorate_activity(output, page, (source / "index.html").read_text(encoding="utf-8")), encoding="utf-8")
    rules = load_rules()
    editorial_stats = Counter()
    for section, snapshot in (("history", history), ("imperial", imperial)):
        dest = output / section
        shutil.copytree(snapshot, dest)
        for suffix, _, _ in ARCHIVE_NAV:
            required = dest / suffix
            if not (required / "index.html" if required.is_dir() else required).is_file():
                raise FileNotFoundError(f"Missing archive destination: {required}")
        count = 0
        for page in dest.rglob("*.html"):
            html = page.read_text(encoding="utf-8")
            if '<meta name="robots" content="noindex,nofollow">' not in html:
                raise ValueError(f"Unreviewed archive indexing change: {page}")
            if page.parent == dest / "stories" and re.fullmatch(r"[0-9]{4}\.html", page.name):
                label = f"{section}/{page.stem}"
                html, stats = edit_story(html, rules.get(label, []), label)
                editorial_stats.update(stats)
            page.write_text(decorate_archive(output, page, section, html), encoding="utf-8")
            count += 1
        print(f"{section}: {count} HTML pages integrated")
    print(f"Annual-story editorial pass: {dict(editorial_stats)}")
    print("Public site assembled: portal, activity, history and imperial")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--history", type=Path, required=True)
    parser.add_argument("--imperial", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    assemble(args.source, args.history, args.imperial, args.output)


if __name__ == "__main__":
    main()
