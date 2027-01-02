#!/usr/bin/env python3
"""Assemble the public AGON site from verified historical snapshots.

The source activity app remains runnable at the repository root for its tests.
Published activity HTML is mounted at /activity/; data and photos retain their
original public URLs. Historical snapshots retain all existing paths; annual essays receive a
conservative reading-edition pass and the public edition gets its SEO policy.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
from collections import Counter

if __package__:
    from .story_editorial import edit_story, load_rules
    from .history_frequent import mount as mount_frequency
    from .archive_quality import patch_archive_apps, remove_coverage_note
    from .site_link_audit import audit as audit_links
    from .site_seo import apply as apply_seo
    from .activity_bundles import mount as mount_activity_bundles
    from .site_accessibility import audit as audit_accessibility
else:
    from story_editorial import edit_story, load_rules
    from history_frequent import mount as mount_frequency
    from archive_quality import patch_archive_apps, remove_coverage_note
    from site_link_audit import audit as audit_links
    from site_seo import apply as apply_seo
    from activity_bundles import mount as mount_activity_bundles
    from site_accessibility import audit as audit_accessibility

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
    return once(r'</head>', f'<link rel="stylesheet" href="{href}?v=4"></head>', html, str(page))


def archive_view(relative: Path) -> str:
    if relative.parts[0] == "stories":
        return "story-index" if relative.name == "index.html" else "story"
    return archive_active(relative)


def imperial_story_index(html: str) -> str:
    """Use the same chronological rows as the postwar index; preserve every title,
    excerpt and href. Fail rather than silently drop a changed source record."""
    groups = list(re.finditer(r'<h2>([0-9]{4})〜([0-9]{4})年</h2>\s*<div class="imperial-grid">(.*?)</div>', html, re.S))
    if not groups:
        return html  # Minimal assembly contract fixture.
    jumps = []
    sections = []
    total = 0
    for group in groups:
        start, end, body = group.groups()
        rows = []
        pattern = r'<a class="imperial-tile" href="([0-9]{4}\.html)"><strong>([0-9]{4})年　(.*?)</strong><small>(.*?)</small></a>'
        for m in re.finditer(pattern, body, re.S):
            href, year, title, synopsis = m.groups()
            if href != year + ".html" or not int(start) <= int(year) <= int(end):
                raise ValueError(f"Imperial annual index: inconsistent year {year}")
            rows.append(f'<a href="{href}"><time>{year}</time><div><h3>{title}</h3><p>{synopsis}</p></div></a>')
        if re.sub(pattern, "", body, flags=re.S).strip() or len(rows) != int(end) - int(start) + 1:
            raise ValueError(f"Imperial annual index: unrecognized entries {start}–{end}")
        total += len(rows)
        jumps.append(f'<a href="#d{start}">{start}年代</a>')
        sections.append(f'<section class="decade-story" id="d{start}"><h2 class="decade-heading">{start}〜{end}年</h2><div class="story-list">' + "".join(rows) + '</div></section>')
    if total != 58:
        raise ValueError(f"Imperial annual index: expected 58 entries, got {total}")
    if any(html[a.end():b.start()].strip() for a,b in zip(groups, groups[1:])):
        raise ValueError("Imperial annual index: unexpected content between decades")
    nav = '<nav class="decade-jumps" aria-label="年代へ移動">' + "".join(jumps) + '</nav>'
    return html[:groups[0].start()] + nav + "".join(sections) + html[groups[-1].end():]


def activate_frequency(dest: Path, bundles: Path) -> None:
    """Add the previously missing mode to the pinned postwar app only."""
    mount_frequency(dest / "data", bundles)
    page=dest / "index.html"
    html=page.read_text(encoding="utf-8")
    html=once(r'<button data-kind="distinctive" aria-pressed="true">特徴語</button>',
              '<button data-kind="frequent" aria-pressed="false">頻出語</button><button data-kind="distinctive" aria-pressed="true">特徴語</button>',html,str(page))
    html=once(r'src="history\.js\?v=[^"]+"','src="history.js?v=6e1-frequent1"',html,str(page))
    html=once(r'ランキングは当年50回かつ3会議以上の語が対象。', '頻出語は当年20回以上の収録・ランキング対象語を出現回数順に最大200位まで表示します。他のランキングは当年50回かつ3会議以上の語が対象。',html,str(page))
    page.write_text(html,encoding="utf-8")
    js=dest / "history.js"
    source=js.read_text(encoding="utf-8")
    source=once(r'const modes=\{\n','const modes={\n  frequent:["頻出語","収録・ランキング対象語を出現回数順に表示（最大200位）。","出現回数"],\n',source,str(js))
    source=once(r'fetch\("data/"\+path\)', 'fetch("data/"+path+((path==="index.json"||path.startsWith("years/"))?"?v=6-frequent1":""))', source,str(js))
    source=once(r'flatMap\(k=>r\[k\]\)', 'flatMap(k=>r[k]||[])',source,str(js))
    js.write_text(source,encoding="utf-8")


def decorate_archive(root: Path, page: Path, section: str, html: str) -> str:
    # Keep the article, data/scripts, IDs and all source links intact.
    html = once(r'<header class="mast">.*?</header>',
                '<a class="agon-skip" href="#agon-main">本文へ</a>' + header(root, page, section), html, str(page))
    html = once(r'<nav class="explore-nav"[^>]*>.*?</nav>', archive_nav(root, page, section), html, str(page))
    relative = page.relative_to(root / section)
    view = archive_view(relative)
    # The pinned archive index tells the browser which year it can safely
    # request immediately, in parallel with the metadata and story catalogue.
    if relative.as_posix() == "index.html":
        index_path = root / section / "data" / "index.json"
        if index_path.is_file():
            index_data = json.loads(index_path.read_text(encoding="utf-8"))
            first, last = int(index_data["first_year"]), int(index_data["last_year"])
            years = [int(a["year"]) for a in index_data["annual"]]
            if years != list(range(first, last + 1)):
                raise ValueError(f"Non-contiguous archive bounds: {section}")
            html = once(r'<html lang="ja">', f'<html lang="ja" data-archive-first-year="{first}" data-archive-last-year="{last}">', html, str(page))
    html, count = re.subn(r'<main(?=\s|>)', f'<main id="agon-main" data-archive-region="{section}" data-archive-view="{view}" tabindex="-1"', html)
    if count != 1:
        raise ValueError(f"{page}: expected one main, got {count}")
    home = rel_url(root, page, "")
    # The internal editorial review pages have their own footer inside <main>.
    # Do not modify that content. Public articles have a site footer after main.
    if html.rfind("</footer>") > html.rfind("</main>"):
        html = once(r'</footer>', f'　<a class="agon-home-return" href="{home}">国会トップ</a></footer>', html, str(page))
    html = html.replace('<div class="story-words" aria-label=','<div class="story-words" role="group" aria-label=')
    html = html.replace('<div class="series-scroll">','<div class="series-scroll" role="region" aria-label="年別ワード出現データ" tabindex="0">')
    html = html.replace('<div class="compare-table-wrap">','<div class="compare-table-wrap" role="region" aria-label="年別ワード比較データ" tabindex="0">')
    if relative.as_posix() == "index.html" and 'id="year-focus"' in html:
        html = once(r'(<div id="year-focus"[^>]*>)',
                    '<label class="agon-detail-year" for="detail-year">原典を確認する年<select id="detail-year"></select></label><div id="year-focus" aria-live="polite">',html,str(page))
        html = once(r'<h2 id="word-title">','<h2 id="word-title" tabindex="-1">',html,str(page))
    if section == "imperial" and relative.as_posix() == "stories/index.html":
        html = imperial_story_index(html)
    if section == "history" and relative.as_posix() == "discovery/index.html" and 'id="found-list"' in html:
        script = rel_url(root, page, "archive-discovery.js")
        html = once(r'<script defer src="discovery\.js\?v=[^"]+"></script>',
                    f'<script defer src="{script}?v=1"></script>', html, str(page))
    css = rel_url(root, page, "archive-ui.css")
    return once(r'</head>', f'<link rel="stylesheet" href="{css}?v=4"></head>',
                shell_css(root, page, html), str(page))


def decorate_activity(root: Path, page: Path, html: str) -> str:
    html = once(r'<html lang="ja">', '<html lang="ja" data-asset-prefix="../" data-activity-bundles="true">', html, str(page))
    # JS/CSS and underlying datasets keep their established root-level URLs.
    html = html.replace('href="./style.css?', 'href="../style.css?')
    html = html.replace('src="./analysis.js?', 'src="../analysis.js?')
    html = html.replace('src="./app.js?', 'src="../app.js?')
    html = once(r'<header class="mast">', header(root, page, "activity") + '\n<div class="mast agon-activity-mast">', html, str(page))
    html = once(r'</header>\s*<nav class="site-nav"', '</div>\n<nav class="site-nav"', html, str(page))
    # The common brand and active tab identify the section. Retain its accessible
    # page heading, but avoid another visible masthead above the session controls.
    html = once(r'<div class="wrap top">.*?</div>',
                '<h1 class="agon-visually-hidden">国会議員活動</h1>', html, str(page))
    html = once(r'<meta name="theme-color" content="#18548a">', '<meta name="theme-color" content="#ffffff">', html, str(page))
    return shell_css(root, page, html)


def assemble(source: Path, history: Path, imperial: Path, output: Path, preview: bool = False) -> None:
    if output.exists() and any(output.iterdir()):
        raise ValueError(f"Output directory must be empty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    for name in ("app.js", "analysis.js", "style.css", ".nojekyll"):
        shutil.copy2(source / name, output / name)
    for name in ("data", "photos"):
        shutil.copytree(source / name, output / name)
    mount_activity_bundles(output / "data")
    for name in ("site-shell.css", "legacy-route.js", "archive-ui.css", "archive-discovery.js"):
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
        if section == "history":
            supplement = source / "portal" / "history-frequent"
            if supplement.is_dir():
                activate_frequency(dest, supplement)
            elif len(list((dest / "data" / "years").glob("*.json"))) == 80:
                raise FileNotFoundError("Frequency supplement missing from complete historical snapshot")
        patch_archive_apps(dest)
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
                html, removed = remove_coverage_note(html)
                editorial_stats["removed_coverage_notes"] += removed
            page.write_text(decorate_archive(output, page, section, html), encoding="utf-8")
            count += 1
        print(f"{section}: {count} HTML pages integrated")
    print(f"Annual-story editorial pass: {dict(editorial_stats)}")
    apply_seo(output, preview=preview)
    audit_links(output)
    audit_accessibility(output)
    print("Public site assembled: portal, activity, history and imperial")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--history", type=Path, required=True)
    parser.add_argument("--imperial", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--preview", action="store_true", help="Keep all pages unindexed; do not create a sitemap")
    args = parser.parse_args()
    assemble(args.source, args.history, args.imperial, args.output, preview=args.preview)


if __name__ == "__main__":
    main()
