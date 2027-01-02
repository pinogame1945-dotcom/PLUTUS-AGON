"""Dependency-free contract tests for the public site assembler."""
import re
import json
import tempfile
import unittest
from pathlib import Path
from scripts.assemble_site import assemble, decorate_archive, header, archive_active, imperial_story_index, ARCHIVE_NAV

from scripts.story_editorial import edit_story, strip_repeated_rank, read_marked, render_first_marks
from scripts.history_frequent import apply_year
from scripts.archive_quality import remove_coverage_note
from scripts.activity_bundles import mount as mount_activity_bundles
from scripts.site_accessibility import audit as audit_accessibility
from scripts.site_link_audit import audit
from scripts.site_seo import apply as apply_seo, validate as validate_seo, BASE as SEO_BASE
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = '''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="robots" content="noindex,nofollow"><title>史料</title></head><body><header class="mast"><a href="../">旧ヘッダー</a></header><nav class="explore-nav" aria-label="旧メニュー"><div class="inner explore-tabs"><a href="./">年別</a></div></nav><main class="inner"><h1>史料</h1><p>本文 <strong>原文</strong> <a href="https://example.org/evidence">原典</a></p><nav aria-label="章"><a href="#part">章</a></nav><h2 id="part">章</h2></main><footer>運営：PLUTUS</footer></body></html>'''

ANNUAL = ARCHIVE.replace('<h2 id="part">章</h2>', """<h2 id="part">章</h2><section class="story-topic"><h2>国会の仕事</h2><p class="story-body"><strong>請願</strong>が2位、<strong>議会</strong>が4位。議員が請願を紹介した。</p><p class="story-body">原典を確認した。締めの文章。</p><div class="story-words"><a href="../?word=1"><span class="word-rank">2位</span>請願</a><a href="../?word=2"><span class="word-rank">4位</span>議会</a></div><details class="story-source"><summary>原典</summary><a href="https://example.org/original">会議録</a></details></section><section class="story-end"><p>本文の太字は関連する特徴語（旧字体・表記の差は読みやすい形に調整）。順位・回数は集計値であり、発言の賛否を示さない。</p><p>上位100語のうち、本文で扱った語：2語。</p><a href="./">一覧</a></section>""")



class SiteStructure(unittest.TestCase):
    def test_deep_archive_links_and_main(self):
        root = Path('/tmp/agon-test')
        page = root / 'history/stories/1959.html'
        out = decorate_archive(root, page, 'history', ARCHIVE)
        self.assertEqual(out.count('class="agon-global-nav"'), 1)
        self.assertIn('href="../../activity/">議員活動', out)
        self.assertIn('href="../" aria-current="true">戦後国会', out)
        self.assertIn('href="../../imperial/">帝国議会', out)
        self.assertIn('href="../debates/">政策論争史', out)
        self.assertIn('href="./" aria-current="page">年別解説', out)
        self.assertIn('href="../../site-shell.css?v=4"', out)
        self.assertIn('href="../../archive-ui.css?v=4"', out)
        self.assertIn('data-archive-view="story"', out)
        self.assertIn('tabindex="-1"',out)
        self.assertIn('name="robots" content="noindex,nofollow"', out)
        # Except for the skip-link anchor, the entire article remains byte-identical.
        old_main = re.search(r'<main[^>]*>(.*?)</main>', ARCHIVE, re.S).group(1)
        new_main = re.search(r'<main[^>]*>(.*?)</main>', out, re.S).group(1)
        self.assertEqual(old_main, new_main)
        self.assertIn('href="../../">国会トップ', out)

    def test_editorial_safe_redundancy_and_exact_edit(self):
        out, stats = edit_story(ANNUAL, [{'heading':'国会の仕事','before':'締めの文章。','after':'新しい締め。'}], 'fixture')
        self.assertIn('<p class="story-body">議員が請願を紹介した。</p>', out)
        self.assertIn('原典を確認した。新しい締め。', out)
        self.assertEqual(stats['source_marks'], 2)
        self.assertEqual(stats['first_feature_marks'], 0)
        self.assertEqual(stats['removed_rank_lists'], 1)
        self.assertEqual(stats['reviewed_sentences'], 1)
        self.assertIn('<strong>原文</strong>', out) # unrelated content preserved
        self.assertIn('href="https://example.org/original"', out)
        self.assertIn('<span class="word-rank">2位</span>請願', out)
        self.assertIn('旧字体や表記の差は読みやすい形に調整した。', out)
        self.assertIn('発言の賛否を示さない。', out)
        self.assertIn('<details class="story-method">', out)
        self.assertNotIn('story-contents', out)
        with self.assertRaises(ValueError):
            edit_story(ANNUAL, [{'heading':'国会の仕事','before':'不存在。','after':''}], 'fixture')

    def test_rank_removal_never_removes_context_or_unmatched_values(self):
        chips = {('請願',2),('議会',4)}
        for original in ['請願が3位。説明。','請願が2位、議会が5位。説明。','請願が2位となった理由を考える。','この年は請願が2位。']:
            self.assertEqual(strip_repeated_rank(original,chips),original)

    def test_first_keyword_across_paragraphs_and_sections(self):
        first = '<p class="story-body">沿岸には<strong>岸</strong>首相。<strong>請願</strong>を紹介。<strong>請願</strong>を審議。</p>'
        second = '<p class="story-body"><strong>請願</strong>を提出、<strong>岸</strong>首相。</p>'
        article = ANNUAL.replace('<p class="story-body"><strong>請願</strong>が2位、<strong>議会</strong>が4位。議員が請願を紹介した。</p>', first)
        topic = re.search(r'<section class="story-topic">.*?</section>', article, re.S)[0]
        article = article.replace(topic, topic + topic.replace(first,second))
        out, stats = edit_story(article, [], 'fixture')
        self.assertIn('沿岸には<strong>岸</strong>首相。<strong>請願</strong>を紹介。請願を審議。',out)
        self.assertIn('<p class="story-body">請願を提出、岸首相。</p>',out)
        self.assertEqual(out.count('<strong>請願</strong>'),1)
        self.assertEqual(out.count('<strong>岸</strong>'),1)
        self.assertEqual(stats['first_feature_marks'],2)
        self.assertEqual(stats['repeated_marks_suppressed'],3)
        self.assertIn('本文の太字は関連する特徴語の初出を示す。',out)

    def test_retains_annotation_after_reviewed_edit_and_rank_removal(self):
        article = ANNUAL.replace('議員が請願を紹介した。','議員が<strong>請願</strong>を紹介した。')
        out, stats = edit_story(article, [{'heading':'国会の仕事','before':'議員が請願を紹介した。','after':'請願を議員が紹介した。'}], 'fixture')
        self.assertIn('<p class="story-body"><strong>請願</strong>を議員が紹介した。</p>',out)
        self.assertEqual(stats['first_feature_marks'],1)

    def test_long_story_contents(self):
        section = re.search(r'<section class="story-topic">.*?</section>', ANNUAL, re.S)[0]
        long = ANNUAL.replace(section,section*7)
        out, stats = edit_story(long, [], 'fixture')
        self.assertEqual(stats['contents'], 1)
        self.assertEqual(out.count('class="story-contents"'),1)
        for i in range(1,8):
            self.assertIn(f'href="#agon-story-{i}"',out)
            self.assertIn(f'id="agon-story-{i}"',out)

    def test_imperial_index_keeps_all_annual_links_titles_and_excerpts(self):
        groups = []
        for start in range(1890,1950,10):
            end = min(1947,start+9)
            rows = "".join(f'<a class="imperial-tile" href="{y}.html"><strong>{y}年　見出し{y}</strong><small>要約{y}。</small></a>' for y in range(start,end+1))
            groups.append(f'<h2>{start}〜{end}年</h2><div class="imperial-grid">{rows}</div>')
        source = "\n".join(groups)
        result = imperial_story_index(source)
        self.assertEqual(result.count('class="decade-story"'),6)
        self.assertEqual(result.count('class="story-list"'),6)
        self.assertEqual(result.count('<time>'),58)
        for y in range(1890,1948):
            self.assertIn(f'<a href="{y}.html"><time>{y}</time><div><h3>見出し{y}</h3><p>要約{y}。</p></div></a>',result)
        with self.assertRaises(ValueError):
            imperial_story_index(source.replace('href="1890.html"','href="1891.html"'))

    def test_discovery_switch_preserves_article_and_anchor(self):
        root = Path('/tmp/agon-test')
        page = root / 'history/discovery/index.html'
        source = ARCHIVE.replace('</head>','<script defer src="discovery.js?v=1"></script></head>').replace('<p>本文','<div id="found-list"><article class="found-item" id="1947-example">発言記録</article></div><p>本文')
        out = decorate_archive(root,page,'history',source)
        self.assertIn('src="../../archive-discovery.js?v=1"',out)
        self.assertNotIn('src="discovery.js?v=1"',out)
        self.assertIn('<article class="found-item" id="1947-example">発言記録</article>',out)

    def test_frequency_addition_keeps_original_rankings_and_sources(self):
        import copy
        anchor={"date":"2026-04-01","speaker":"議員","count":10,"url":"https://kokkai.ndl.go.jp/txt/123/1"}
        annual={"year":2026,"tokens":1000000,"word_count":250,"speech_records":500,"terms_min_count":20,"meetings":100}
        target={"year":2026,"distinctive":[{"word":"語0","count":250}],"candidate_counts":{"distinctive":1},"evidence":{"0":[anchor]}}
        before=copy.deepcopy(target)
        rows=[[i,f"語{i}",250-i,20,1,[anchor]] for i in range(200)]
        bundle={"tokens":annual["tokens"],"word_count":annual["word_count"],"speech_records":annual["speech_records"],"candidate_count":240,"rows":rows}
        def series(word):return {2026:250-int(word[1:])}
        added=apply_year(target,annual,bundle,set(),series)
        self.assertEqual(added,(199,199))
        self.assertEqual(target["distinctive"],before["distinctive"])
        self.assertEqual(target["evidence"]["0"],before["evidence"]["0"])
        self.assertEqual(target["frequent"][0]["count"],250)
        self.assertEqual(target["frequent"][-1]["count"],51)
        self.assertEqual(target["frequent"][0]["per_10000"],2.5)
        with self.assertRaises(ValueError):
            apply_year(copy.deepcopy(before),annual,bundle,{"語0"},series)

    def test_only_boilerplate_coverage_removed(self):
        note = '<p class="imperial-meta">収録発言は1947-02〜1947-03に限られる。収録発言の約95%は3月に集中している。 会期の偏りを踏まえて読みたい。</p>'
        short = '<p class="imperial-meta">収録発言の約55%は3月に集中している。 会期の偏りを踏まえて読みたい。</p>'
        other = '<p class="imperial-meta">1947年 · 32,123発言</p>'
        narrative = '<p class="story-body">会期の偏りを踏まえて読みたい。議員の発言。</p>'
        source = other + note + '\n' + short + narrative
        self.assertEqual(remove_coverage_note(source), (other+narrative, 2))

    def test_link_audit_rejects_missing_paths_anchors_and_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            page = root/'index.html'
            page.write_text('<h1 id="first">Title</h1><a href="#first">Valid</a><a href="https://example.org/unknown">External</a>')
            self.assertEqual(audit(root), (1,1))
            for broken in ['<a href="missing.html">bad</a>', '<a href="#missing">bad</a>', '<p id="first">Dup</p>', '<a href="/outside.html">outside</a>']:
                current = page.read_text()
                page.write_text(current+broken)
                with self.assertRaises(ValueError):
                    audit(root)
                page.write_text(current)

    def test_seo_keeps_review_unlisted_and_merges_only_identical_imperial_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            paths = ['index.html','history/discovery/review-1947-1956.html',
                     'imperial/themes/5.html','imperial/debates/3.html']
            theme = ARCHIVE.replace('<h1>史料</h1>', '<h1>労働と農業</h1><section class="imperial-card"><h2>小作</h2><p>原典リンク</p></section>')
            for name in paths:
                p = root/name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(theme if name.startswith('imperial/') else ARCHIVE, encoding='utf-8')
            review = root/paths[1]
            original = review.read_text()
            self.assertEqual(apply_seo(root), (2,1,1))
            self.assertEqual(review.read_text(), original)
            duplicate = (root/paths[3]).read_text()
            self.assertIn(f'rel="canonical" href="{SEO_BASE}imperial/themes/5.html"', duplicate)
            self.assertIn('name="robots" content="index,follow"', duplicate)
            sitemap = (root/'sitemap.xml').read_text()
            self.assertIn(SEO_BASE+'imperial/themes/5.html', sitemap)
            self.assertNotIn('review-', sitemap)
            self.assertNotIn('debates/3.html', sitemap)
            (root/paths[3]).write_text(duplicate.replace('原典リンク','新しい解説'))
            with self.assertRaises(ValueError):
                validate_seo(root)

    def test_static_accessibility_rejects_unlabelled_controls(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            page=root/'index.html'
            text='<html lang="ja"><body><a href="#main">本文へ</a><main id="main" tabindex="-1"><h1>国会</h1><label for="query">検索</label><input id="query"><img alt="" src="x"></main></body></html>'
            page.write_text(text)
            self.assertEqual(audit_accessibility(root),1)
            for replacement in ('<input id="unnamed">','<img src="x">','<button></button>'):
                page.write_text(text.replace('<input id="query">',replacement))
                with self.assertRaises(ValueError):
                    audit_accessibility(root)

    def test_preview_never_advertises_search_indexing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'index.html').write_text(ARCHIVE)
            self.assertEqual(apply_seo(root,preview=True),(1,0,0))
            self.assertIn('name="robots" content="noindex,nofollow"',(root/'index.html').read_text())
            self.assertFalse((root/'sitemap.xml').exists())
            self.assertEqual(validate_seo(root,preview=True),(1,0,0))

    def test_active_sections(self):
        for filename, active in [('index.html','ranking'),('topics/tax.html','themes'),('themes/tax.html','themes'),('themes.html','themes'),('debates/index.html','debates'),('compare.html','compare'),('timeline.html','timeline'),('discovery/review-1947-1956.html','discovery')]:
            with self.subTest(filename=filename):
                self.assertEqual(archive_active(Path(filename)), active)

    def test_activity_bundles_preserve_every_record_and_archived_session(self):
        import shutil
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)/'data'
            shutil.copytree(ROOT/'data',root,ignore=shutil.ignore_patterns('archive'))
            archive = root/'archive'/'221'
            archive.mkdir(parents=True)
            for file in root.glob('*.json'):
                shutil.copy2(file,archive/file.name)
            meta = json.loads((archive/'meta.json').read_text())
            meta['session'],meta['revision'] = 221,'archived-revision'
            (archive/'meta.json').write_text(json.dumps(meta,ensure_ascii=False))
            original = {p:p.read_bytes() for p in root.rglob('*.json')}
            mount_activity_bundles(root)
            for p,raw in original.items():
                self.assertEqual(p.read_bytes(),raw)
            for directory in (root,archive):
                meta = json.loads((directory/'meta.json').read_text())
                for house,files in meta['files'].items():
                    parts = [json.loads((directory/f).read_text()) for f in files]
                    expected = {'members':[m for part in parts for m in part['members']],
                                'events':{k:v for part in parts for k,v in part['events'].items()}}
                    for kind,records in expected.items():
                        bundle = json.loads((directory/f'activity-{house}-{kind}.json').read_text())
                        self.assertEqual(bundle,{'revision':str(meta.get('revision') or meta.get('asOf') or meta['version']),
                                                 'house':house,'kind':kind,kind:records})

    def test_full_assembly_and_unchanged_source(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            source = folder/'source'; source.mkdir()
            for file in ('index.html','app.js','analysis.js','style.css','.nojekyll'):
                if file == '.nojekyll': (source/file).touch()
                else: (source/file).write_bytes((ROOT/file).read_bytes())
            for directory in ('data','photos','portal'):
                (source/directory).mkdir()
            for file in ('index.html','site-shell.css','legacy-route.js','archive-ui.css','archive-discovery.js'):
                (source/'portal'/file).write_bytes((ROOT/'portal'/file).read_bytes())
            (source/'data'/'example.json').write_text('{}')
            (source/'photos'/'example.webp').write_bytes(b'example')
            for region in ('history','imperial'):
                snapshot = folder/region; snapshot.mkdir()
                for suffix, _, _ in ARCHIVE_NAV:
                    page = snapshot/suffix
                    if not suffix or suffix.endswith('/'):
                        page = page/'index.html'
                    page.parent.mkdir(parents=True,exist_ok=True)
                    page.write_text(ARCHIVE,encoding='utf-8')
                page = snapshot/'stories'/'0001.html'; page.write_text(ANNUAL,encoding='utf-8')
            output = folder/'site'
            assemble(source,folder/'history',folder/'imperial',output)
            portal = (output/'index.html').read_text()
            self.assertIn('国会の記録',portal)
            self.assertIn('href="activity/"',portal)
            self.assertIn('href="history/"',portal)
            self.assertIn('href="imperial/"',portal)
            act = (output/'activity'/'index.html').read_text()
            self.assertIn('data-asset-prefix="../"',act)
            self.assertIn('src="../app.js?',act)
            self.assertIn('href="../history/"',act)
            self.assertIn('href="../imperial/"',act)
            self.assertIn('id="content"',act)
            self.assertIn('<h1 class="agon-visually-hidden">国会議員活動</h1>',act)
            self.assertNotIn('class="wrap top"',act)
            self.assertIn('id="session-select"',act)
            self.assertIn('site-shell.css?v=4',act)
            self.assertIn('site-shell.css?v=4',portal)
            self.assertNotIn('archive-ui.css', act)
            self.assertNotIn('archive-ui.css', portal)
            self.assertEqual((source/'index.html').read_bytes(),(ROOT/'index.html').read_bytes())
            self.assertEqual((output/'data'/'example.json').read_text(),'{}')
            self.assertEqual((output/'photos'/'example.webp').read_bytes(),b'example')
            self.assertEqual((folder/'history'/'stories'/'0001.html').read_text(),ANNUAL)
            self.assertIn('name="robots" content="index,follow"',(output/'history'/'stories'/'0001.html').read_text())
            self.assertIn(f'rel="canonical" href="{SEO_BASE}history/stories/0001.html"',(output/'history'/'stories'/'0001.html').read_text())
            self.assertEqual(validate_seo(output), (18,0,0))
            self.assertFalse((output/'activity'/'data').exists())
            with self.assertRaises(ValueError):
                assemble(source,folder/'history',folder/'imperial',output)


if __name__ == '__main__':
    unittest.main()
