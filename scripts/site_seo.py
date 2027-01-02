"""Apply an explicit search-publication policy to assembled AGON HTML.

The verified history source snapshots stay noindex on their own branches. Only
the assembled public edition is indexed. Search review drafts and canonical
aliases do not appear in the sitemap.
"""
from __future__ import annotations

import argparse
from collections import Counter
from html import escape, unescape
from pathlib import Path
import json
import re
import xml.etree.ElementTree as ET

BASE = "https://pinogame1945-dotcom.github.io/PLUTUS-AGON/"
NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
BRAND = "PLUTUS 国会"
SECTIONS = {"history": ("戦後国会", "1947〜2026年", "国会会議録"),
            "imperial": ("帝国議会", "1890〜1947年", "帝国議会会議録")}
REVIEW = re.compile(r"history/discovery/review-\d{4}-\d{4}\.html")
CARDS = re.compile(r'<section class="imperial-card">.*?</section>', re.S)
TITLE = re.compile(r'<title>(.*?)</title>', re.S)
DESC = re.compile(r'<meta name="description" content="([^"]*)"\s*/?>')
ROBOTS = re.compile(r'<meta name="robots" content="([^"]*)"\s*/?>')
CANONICAL = re.compile(r'<link rel="canonical" href="([^"]*)"\s*/?>')


def plain(s: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]*>", "", s))).strip()


def extract(html: str, pattern: str) -> str:
    m = re.search(pattern, html, re.S)
    return plain(m[1]) if m else ""


def url(path: Path) -> str:
    value = path.as_posix()
    if value == "index.html":
        value = ""
    elif value.endswith("/index.html"):
        value = value[:-len("index.html")]
    return BASE + value


def aliases(root: Path) -> dict[Path, Path]:
    """Only canonicalize a debates page when its full evidence cards match."""
    region = root / "imperial"
    themes = {}
    for page in (region / "themes").glob("*.html"):
        cards = tuple(CARDS.findall(page.read_text(encoding="utf-8")))
        if cards:
            themes.setdefault(cards, []).append(page.relative_to(root))
    duplicates = {}
    for page in (region / "debates").glob("*.html"):
        if not page.stem.isdecimal():
            continue
        cards = tuple(CARDS.findall(page.read_text(encoding="utf-8")))
        targets = themes.get(cards, [])
        if not cards or len(targets) != 1:
            raise ValueError(f"Review Imperial debate before changing its canonical: {page}")
        duplicates[page.relative_to(root)] = targets[0]
    return duplicates


def policy(path: Path) -> str:
    key = path.as_posix()
    if REVIEW.fullmatch(key):
        return "review"
    if key in ("index.html", "activity/index.html"):
        return "public"
    if path.parts[0] in SECTIONS:
        sub = Path(*path.parts[1:])
        if sub.as_posix() in ("index.html", "timeline.html", "themes.html", "compare.html",
                             "stories/index.html", "discovery/index.html", "debates/index.html"):
            return "public"
        if len(sub.parts) == 2 and sub.parts[0] == "stories" and re.fullmatch(r"\d{4}\.html", sub.name):
            return "public"
        if len(sub.parts) == 2 and sub.suffix == ".html" and (
            (path.parts[0] == "history" and sub.parts[0] in ("topics", "debates")) or
            (path.parts[0] == "imperial" and sub.parts[0] in ("themes", "debates") and sub.stem.isdecimal())
        ):
            return "public"
    raise ValueError(f"New HTML page needs an explicit search policy: {path}")


def content_info(path: Path, html: str) -> tuple[str, str, str, str]:
    """Return title, description, truthful headline, and schema type."""
    key = path.as_posix()
    if key == "index.html":
        title = "国会議事録・議員活動データ"
        return title, "国会議員の活動ランキング、戦後国会1947〜2026年と帝国議会1890〜1947年の会議録を探索。年別解説、特徴語・頻出語、歴史年表、原典リンクを掲載。", title, "WebSite"
    if key == "activity/index.html":
        title = "国会議員の活動ランキング・議員名鑑"
        return title, "衆議院・参議院の公開記録から議員の活動を会期・会派・役割別に比較。議員名鑑、活動記録、委員会、内閣法案、集計ルールを掲載。", title, "WebPage"
    section, years, records = SECTIONS[path.parts[0]]
    sub = Path(*path.parts[1:]).as_posix()
    general = {
        "index.html": (f"{section}の頻出語・特徴語ランキング（{years}）",
                       f"{years}の{records}を年別に分析。頻出語・特徴語・前年比ランキング、出現回数と会議数、言葉の推移、代表発言の原典を探索。", "WebPage"),
        "timeline.html": (f"{section}の歴史年表（{years}）",
                          f"{years}に議会で特徴的だった言葉を年代別にたどる。各年の{records}分析、収録発言数、年別解説へ移動できる歴史年表。", "CollectionPage"),
        "themes.html": (f"{section}のテーマ別分析",
                        f"{years}の{records}から政治・経済・社会のテーマ別に議論や関連語の出現傾向を探索する。", "CollectionPage"),
        "compare.html": (f"{section}のワード比較",
                         f"{years}の{records}で最大4語の出現回数・出現率を比較。任意の期間の推移をグラフと年別データで確認できる。", "WebPage"),
        "stories/index.html": (f"{section}の年別解説（{years}）",
                               f"{years}の各年に特徴的だった言葉を手がかりに、当時の政治・経済・社会の議論を{records}の原典とともに読む。", "CollectionPage"),
        "discovery/index.html": (f"{section}の国会発掘録",
                                 ("1947〜2026年の国会会議録から漫画・アニメ、文化、スポーツ、暮らし、技術などの意外な議論を発掘。人物やキーワードで検索できる。" if section == "戦後国会" else "1890〜1947年の帝国議会会議録からラジオ、放送、文化、暮らし・技術に関する発言候補と原典を探す。"), "CollectionPage"),
        "debates/index.html": (f"{section}の政策論争史",
                               ("国会の質疑をつなぎ、消費税、少子化対策、企業献金、東京一極集中など戦後の政策論争の経緯を読む。" if section == "戦後国会" else "1890〜1947年の帝国議会会議録で政治・財政・外交・労働などの政策上の争点を調べる。関連語と代表発言の原典への入口。"), "CollectionPage"),
    }
    if sub in general:
        title, desc, schema = general[sub]
        return title, desc, title, schema

    heading = extract(html, r'<h1[^>]*>(.*?)</h1>')
    if not heading:
        raise ValueError(f"Missing headline: {path}")
    if path.parent.name == "stories":
        year = path.stem
        lede = extract(html, r'<p class="story-lede">(.*?)</p>') or extract(html, r'<p class="story-body">(.*?)</p>')
        if not lede:
            raise ValueError(f"Missing story summary: {path}")
        return f"{year}年の{section}｜{heading}", f"{year}年の{section}。{lede}", heading, "Article"

    original_title = extract(html, r'<title>(.*?)</title>').rsplit(" | ", 1)[0]
    if path.parts[0] == "history":
        description = extract(html, r'<meta name="description" content="([^"]*)"') or extract(html, r'<p class="(?:subtitle|story-lede|topic-lede|debate-lede)">(.*?)</p>')
        if not description:
            raise ValueError(f"Missing editorial description: {path}")
        return f"{original_title}｜{section}", description, heading, "Article"
    words = [extract(card, r'<h2[^>]*>(.*?)</h2>') for card in CARDS.findall(html)]
    if not words or not all(words):
        raise ValueError(f"Missing Imperial subject terms: {path}")
    label = "政策論争史" if path.parent.name == "debates" else "テーマ別分析"
    return (f"{heading}｜{section}の{label}",
            f"帝国議会の{heading}を調べる。{'・'.join(words)}の出現率、出現回数、会議数、代表発言候補と原典を掲載。{years}の帝国議会会議録。", heading, "WebPage")


def trim_description(desc: str) -> str:
    desc = plain(desc)
    if len(desc) <= 160:
        return desc
    # Prefer a natural sentence boundary without writing a new historical claim.
    cut = desc[:160].rfind("。")
    return desc[:cut+1] if cut >= 75 else desc[:159] + "…"


def replace_title(html: str, title: str) -> str:
    result, n = TITLE.subn(lambda _: "<title>" + escape(title) + "</title>", html)
    if n != 1:
        raise ValueError("Expected one HTML title")
    return result


def decorate(path: Path, html: str, canonical: Path | None = None, preview: bool = False) -> str:
    if policy(path) == "review":
        if ROBOTS.findall(html) != ["noindex,nofollow"]:
            raise ValueError(f"Review page lost source robots guard: {path}")
        return html
    if CANONICAL.search(html) or "application/ld+json" in html or 'property="og:' in html:
        raise ValueError(f"Source metadata needs reconciliation: {path}")
    title, desc, headline, schema = content_info(path, html)
    title += " | " + BRAND
    desc = trim_description(desc)
    canonical_url = url(canonical or path)
    html = replace_title(html, title)
    html = DESC.sub("", html)
    html = ROBOTS.sub("", html)
    meta = [
        f'<meta name="robots" content="{'noindex,nofollow' if preview else 'index,follow'}">',
        f'<meta name="description" content="{escape(desc,quote=True)}">',
        f'<link rel="canonical" href="{canonical_url}">',
        '<meta property="og:site_name" content="PLUTUS 国会">',
        '<meta property="og:locale" content="ja_JP">',
        f'<meta property="og:type" content="{"article" if schema == "Article" else "website"}">',
        f'<meta property="og:title" content="{escape(title,quote=True)}">',
        f'<meta property="og:description" content="{escape(desc,quote=True)}">',
        f'<meta property="og:url" content="{canonical_url}">',
        '<meta name="twitter:card" content="summary">',
        f'<meta name="twitter:title" content="{escape(title,quote=True)}">',
        f'<meta name="twitter:description" content="{escape(desc,quote=True)}">',
    ]
    if canonical is None:
        publisher = {"@type": "Organization", "name": "PLUTUS", "url": "https://plutus-jp.com/"}
        data = {"@context": "https://schema.org", "@type": schema,
                "@id": canonical_url+"#"+("website" if schema == "WebSite" else "page"),
                "url": canonical_url, "name": title, "description": desc,
                "inLanguage": "ja", "publisher": publisher}
        if schema != "WebSite":
            data["isPartOf"] = {"@type": "WebSite", "@id": BASE+"#website", "url": BASE, "name": BRAND}
        if schema == "Article":
            data.update(headline=headline, mainEntityOfPage={"@type":"WebPage","@id":canonical_url})
        # Avoid fabricated authors, article dates, thumbnails and modification dates.
        payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
        meta.append(f'<script type="application/ld+json">{payload}</script>')
    if html.count("</head>") != 1:
        raise ValueError(f"Missing unique HTML head: {path}")
    return html.replace("</head>", "\n" + "\n".join(meta) + "\n</head>", 1)


def validate(root: Path, preview: bool = False) -> tuple[int, int, int]:
    duplicate = aliases(root)
    wanted = set()
    titles = set()
    descriptions = set()
    review_count = 0
    for page in root.rglob("*.html"):
        path = page.relative_to(root)
        html = page.read_text(encoding="utf-8")
        if policy(path) == "review":
            if ROBOTS.findall(html) != ["noindex,nofollow"] or CANONICAL.search(html):
                raise ValueError(f"Review page unexpectedly promoted: {path}")
            review_count += 1
            continue
        expected = url(duplicate.get(path, path))
        if ROBOTS.findall(html) != ["noindex,nofollow" if preview else "index,follow"] or CANONICAL.findall(html) != [expected]:
            raise ValueError(f"Invalid SEO robots/canonical: {path}")
        title, desc = TITLE.findall(html), DESC.findall(html)
        if len(title) != 1 or len(desc) != 1 or not plain(desc[0]) or not all([
            f'property="og:url" content="{expected}"' in html, 'name="twitter:card"' in html,
        ]):
            raise ValueError(f"Missing or conflicting search/share metadata: {path}")
        if path in duplicate:
            if not (root / duplicate[path]).is_file():
                raise ValueError(f"Missing canonical destination: {path}")
            continue
        if title[0] in titles or desc[0] in descriptions:
            raise ValueError(f"Duplicate canonical title or description: {path}")
        titles.add(title[0])
        descriptions.add(desc[0])
        wanted.add(expected)
        structured = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        if len(structured) != 1 or json.loads(structured[0])["url"] != expected:
            raise ValueError(f"Invalid structured data: {path}")
    if preview:
        if (root / "sitemap.xml").exists():
            raise ValueError("Preview must not advertise a sitemap")
        print(f"SEO preview audit: {len(wanted)} eligible canonical URLs; {review_count} review pages; {len(duplicate)} aliases; all noindex")
        return len(wanted), review_count, len(duplicate)
    tree = ET.parse(root / "sitemap.xml").getroot()
    rows = [n.text for n in tree.findall(f"{{{NS}}}url/{{{NS}}}loc")]
    if tree.tag != f"{{{NS}}}urlset" or len(rows) != len(set(rows)) or set(rows) != wanted:
        raise ValueError("Sitemap must contain every canonical public URL exactly once")
    print(f"SEO audit: {len(wanted)} canonical public URLs; {review_count} noindex review pages; {len(duplicate)} canonical aliases")
    return len(wanted), review_count, len(duplicate)


def apply(root: Path, preview: bool = False) -> tuple[int, int, int]:
    duplicate = aliases(root)
    listing = []
    for page in sorted(root.rglob("*.html")):
        path = page.relative_to(root)
        html = page.read_text(encoding="utf-8")
        if policy(path) == "review":
            decorate(path, html)
            continue
        page.write_text(decorate(path, html, duplicate.get(path), preview=preview), encoding="utf-8")
        if path not in duplicate:
            listing.append(url(path))
    if preview:
        return validate(root, preview=True)
    ET.register_namespace("", NS)
    sitemap = ET.Element(f"{{{NS}}}urlset")
    for location in sorted(listing):
        ET.SubElement(ET.SubElement(sitemap, f"{{{NS}}}url"), f"{{{NS}}}loc").text = location
    ET.indent(sitemap, space="  ")
    ET.ElementTree(sitemap).write(root / "sitemap.xml", encoding="utf-8", xml_declaration=True)
    return validate(root)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", type=Path, required=True)
    p.add_argument("--preview", action="store_true", help="Validate the unindexed AGON verification edition")
    args = p.parse_args()
    validate(args.check, preview=args.preview)
