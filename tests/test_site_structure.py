"""Dependency-free contract tests for the public site assembler."""
import re
import tempfile
import unittest
from pathlib import Path
from scripts.assemble_site import assemble, decorate_archive, header, archive_active, ARCHIVE_NAV

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = '''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="robots" content="noindex,nofollow"><title>史料</title></head><body><header class="mast"><a href="../">旧ヘッダー</a></header><nav class="explore-nav" aria-label="旧メニュー"><div class="inner explore-tabs"><a href="./">年別</a></div></nav><main class="inner"><h1>史料</h1><p>本文 <strong>原文</strong> <a href="https://example.org/evidence">原典</a></p><nav aria-label="章"><a href="#part">章</a></nav><h2 id="part">章</h2></main><footer>運営：PLUTUS</footer></body></html>'''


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
        self.assertIn('href="../../site-shell.css?v=1"', out)
        self.assertIn('name="robots" content="noindex,nofollow"', out)
        # Except for the skip-link anchor, the entire article remains byte-identical.
        old_main = re.search(r'<main[^>]*>(.*?)</main>', ARCHIVE, re.S).group(1)
        new_main = re.search(r'<main[^>]*>(.*?)</main>', out, re.S).group(1)
        self.assertEqual(old_main, new_main)
        self.assertIn('href="../../">国会トップ', out)

    def test_active_sections(self):
        for filename, active in [('index.html','ranking'),('topics/tax.html','themes'),('themes/tax.html','themes'),('themes.html','themes'),('debates/index.html','debates'),('compare.html','compare'),('timeline.html','timeline'),('discovery/review-1947-1956.html','discovery')]:
            with self.subTest(filename=filename):
                self.assertEqual(archive_active(Path(filename)), active)

    def test_full_assembly_and_unchanged_source(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            source = folder/'source'; source.mkdir()
            for file in ('index.html','app.js','analysis.js','style.css','.nojekyll'):
                if file == '.nojekyll': (source/file).touch()
                else: (source/file).write_bytes((ROOT/file).read_bytes())
            for directory in ('data','photos','portal'):
                (source/directory).mkdir()
            for file in ('index.html','site-shell.css','legacy-route.js'):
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
                page = snapshot/'stories'/'1947.html'; page.write_text(ARCHIVE,encoding='utf-8')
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
            self.assertEqual((output/'data'/'example.json').read_text(),'{}')
            self.assertEqual((output/'photos'/'example.webp').read_bytes(),b'example')
            self.assertEqual((folder/'history'/'stories'/'1947.html').read_text(),ARCHIVE)
            self.assertIn('noindex,nofollow',(output/'history'/'stories'/'1947.html').read_text())
            self.assertFalse((output/'activity'/'data').exists())
            with self.assertRaises(ValueError):
                assemble(source,folder/'history',folder/'imperial',output)


if __name__ == '__main__':
    unittest.main()
