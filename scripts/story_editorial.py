"""Conservative reading-edition transforms for pinned annual-story snapshots.

Only remove redundant presentation, and apply reviewed, exact sentence replacements
in their specified section. Never generate quotations or change the source links.
"""
from __future__ import annotations

from collections import Counter
from html import escape, unescape
from pathlib import Path
import json
import re

TOPIC = re.compile(r'<section class="story-topic">(.*?)</section>', re.S)
BODY = re.compile(r'<p class="story-body">(.*?)</p>', re.S)
WORDS = re.compile(r'<span class="word-rank">(\d+)位</span>(.*?)</a>', re.S)
HEADING = re.compile(r'<h2>(.*?)</h2>', re.S)
FOOTER = re.compile(r'(<section class="story-end">)\s*(<p>.*?</p>)\s*(<p>.*?</p>)', re.S)
RANK = re.compile(r'(.+?)が(?:特徴語)?([0-9]+)位')
MARK = re.compile(r'<strong>(.*?)</strong>', re.S)
BOLD_NOTE = re.compile(r'本文の太字は関連する特徴語（([^）]+)）。')


def plain(value: str) -> str:
    return unescape(re.sub(r'<[^>]+>', '', value)).strip()


def strip_repeated_rank(text: str, chips: set[tuple[str, int]]) -> str:
    """Remove an opening list only if every literal term and rank matches a chip."""
    first, sep, rest = text.partition('。')
    if not sep:
        return text
    entries = [RANK.fullmatch(plain(part)) for part in first.split('、')]
    if not entries or not all(entries):
        return text
    if all((m[1].strip(), int(m[2])) in chips for m in entries):
        return rest.lstrip()
    return text


def read_marked(value: str) -> tuple[str, list[tuple[int, int]]]:
    """Read the original annotation, not a fresh substring search of the article."""
    chunks = []
    ranges = []
    cursor = offset = 0
    for m in MARK.finditer(value):
        prefix, word = unescape(value[cursor:m.start()]), unescape(m[1])
        chunks.extend((prefix, word))
        offset += len(prefix)
        ranges.append((offset, offset + len(word)))
        offset += len(word)
        cursor = m.end()
    chunks.append(unescape(value[cursor:]))
    return ''.join(chunks), ranges


def replace_marked(text: str, ranges: list[tuple[int, int]], start: int, end: int,
                   replacement: str) -> tuple[str, list[tuple[int, int]]]:
    """Keep existing annotations outside a reviewed edit; carry retained words inside it."""
    delta = len(replacement) - (end - start)
    result = []
    for left, right in ranges:
        if right <= start:
            result.append((left, right))
        elif left >= end:
            result.append((left + delta, right + delta))
        elif left >= start and right <= end:
            word = text[left:right]
            # Reuse only originally marked text that survives the reviewed replacement.
            at = replacement.find(word)
            if at != -1:
                result.append((start + at, start + at + len(word)))
        else:
            raise ValueError('Editorial edit splits a source keyword annotation')
    return text[:start] + replacement + text[end:], sorted(set(result))


def feature_keys(word: str, terms: set[str]) -> set[str]:
    """Match the source's compound presentation to related feature words."""
    if word in terms:
        return {word}
    matches = {t for t in terms if t in word}
    # Where a compound is itself a ranked word, do not also count its substrings.
    return {t for t in matches if not any(t != other and t in other for other in matches)} or {word}


def render_first_marks(text: str, ranges: list[tuple[int, int]], terms: set[str],
                       seen: set[str], stats: Counter) -> str:
    output_ranges = []
    for left, right in ranges:
        word = text[left:right]
        keys = feature_keys(word, terms)
        fresh = keys - seen
        if not fresh:
            stats['repeated_marks_suppressed'] += 1
            continue
        seen.update(fresh)
        stats['first_feature_marks'] += 1
        if fresh == keys:
            output_ranges.append((left, right))
        else:
            # In a compound with both new and previously shown feature words,
            # only the new portion stays bold.
            for key in fresh:
                at = word.find(key)
                if at != -1:
                    output_ranges.append((left + at, left + at + len(key)))
    merged = []
    for left, right in sorted(output_ranges):
        if merged and left < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], right))
        else:
            merged.append((left, right))
    chunks = []
    cursor = 0
    for left, right in merged:
        chunks.extend((escape(text[cursor:left], quote=False),
                       '<strong>' + escape(text[left:right], quote=False) + '</strong>'))
        cursor = right
    chunks.append(escape(text[cursor:], quote=False))
    return ''.join(chunks)


def edit_story(html: str, rules: list[dict], label: str) -> tuple[str, Counter]:
    stats = Counter(pages=1)
    seen = set()
    seen_features: set[str] = set()
    terms = {plain(word) for _, word in WORDS.findall(html) if plain(word)}
    def topic(match: re.Match) -> str:
        content = match[1]
        heading = HEADING.search(content)
        if not heading or not BODY.search(content):
            raise ValueError(f'{label}: malformed story section')
        name = plain(heading[1])
        chips = {(plain(word), int(rank)) for rank, word in WORDS.findall(content)}
        relevant = [(i, r) for i, r in enumerate(rules) if r['heading'] == name]
        bodies = list(BODY.finditer(content))
        for idx, r in relevant:
            if idx in seen:
                raise ValueError(f'{label}: duplicate heading for editorial rule: {name}')
            seen.add(idx)
        number = 0
        def paragraph(p: re.Match) -> str:
            nonlocal number
            number += 1
            text, ranges = read_marked(p[1])
            stats['source_marks'] += len(ranges)
            # Exact reviewed edits are confined to the original body paragraph.
            for idx, rule in relevant:
                before, after = rule['before'], rule['after']
                if before in text:
                    if text.count(before) != 1 or applied[idx]:
                        raise ValueError(f'{label}: ambiguous sentence: {rule["before"]}')
                    start = text.index(before)
                    text, ranges = replace_marked(text, ranges, start, start + len(before), after)
                    applied[idx] += 1
                    stats['reviewed_sentences'] += 1
            if number == 1:
                trimmed = strip_repeated_rank(text, chips)
                # Do not remove the only paragraph even if all it contains is ranks.
                if trimmed != text and (trimmed.strip() or len(bodies) > 1):
                    text, ranges = replace_marked(text, ranges, 0, len(text) - len(trimmed), '')
                    stats['removed_rank_lists'] += 1
            if not text.strip() and len(bodies) > 1:
                stats['removed_empty_paragraphs'] += 1
                return ''
            marked = render_first_marks(text, ranges, terms, seen_features, stats)
            return f'<p class="story-body">{marked}</p>'
        content = BODY.sub(paragraph, content)
        if not BODY.search(content):
            raise ValueError(f'{label}: empty story section after edits')
        return f'<section class="story-topic">{content}</section>'
    applied = Counter()
    html, count = TOPIC.subn(topic, html)
    if not count:
        raise ValueError(f'{label}: annual story contains no sections')
    stats['sections'] = count
    if any(applied[i] != 1 for i in range(len(rules))):
        missing = [r['heading'] for i,r in enumerate(rules) if applied[i] != 1]
        raise ValueError(f'{label}: stale editorial rules: {missing}')
    def footer(match: re.Match) -> str:
        def note(m: re.Match) -> str:
            return '本文の太字は関連する特徴語の初出を示す。' + ('旧字体や表記の差は読みやすい形に調整した。' if '旧字体' in m[1] else '')
        method, count = BOLD_NOTE.subn(note, match[2])
        if count != 1:
            raise ValueError(f'{label}: unexpected methodology note')
        # Original coverage remains a property of the source edition, not a new count.
        coverage = match[3].replace('本文で扱った語：', '解説で参照した語：')
        return (match[1] + '<details class="story-method"><summary>集計方法・編集範囲</summary>'
                + method + coverage + '</details>')
    html, count = FOOTER.subn(footer, html)
    if count != 1:
        raise ValueError(f'{label}: missing or repeated methodology block')
    # For long stories only, allow readers to jump to existing section headings.
    if stats['sections'] >= 7:
        links = []
        def anchor(m: re.Match) -> str:
            i = len(links) + 1
            ident = f'agon-story-{i}'
            h = HEADING.search(m[1])
            links.append(f'<li><a href="#{ident}">{escape(plain(h[1]))}</a></li>')
            return m[0].replace('<h2>', f'<h2 id="{ident}">', 1)
        html = TOPIC.sub(anchor, html)
        marker = '<section class="story-topic">'
        html = html.replace(marker, '<details class="story-contents"><summary>目次</summary><ol>'
                            + ''.join(links) + '</ol></details>' + marker, 1)
        stats['contents'] += 1
    return html, stats


def load_rules() -> dict:
    return json.loads(Path(__file__).with_name('story_edits.json').read_text(encoding='utf-8'))
