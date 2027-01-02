"""Fail publication on broken assembled-site paths, anchors and duplicate IDs.

External source URLs are not requested (their availability is independent of AGON).
"""
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = Counter()
        self.refs = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get('id'):
            self.ids[attrs['id']] += 1
        if tag in ('a', 'link', 'script', 'img', 'source', 'iframe'):
            for key in ('href', 'src'):
                if attrs.get(key):
                    self.refs.append(attrs[key])


def audit(root: Path) -> tuple[int, int]:
    root = root.resolve()
    pages = {}
    for path in root.rglob('*.html'):
        parser = Page()
        parser.feed(path.read_text(encoding='utf-8'))
        pages[path] = parser
    issues = []
    count = 0
    prefix = '/PLUTUS-AGON/'
    for path, page in pages.items():
        name = path.relative_to(root)
        for ident, total in page.ids.items():
            if total > 1:
                issues.append(f'{name}: duplicate ID {ident}')
        for ref in page.refs:
            url = urlsplit(ref)
            # Absolute GitHub Pages URLs for this site are also internal.
            if url.netloc and not (url.netloc == 'pinogame1945-dotcom.github.io' and url.path.startswith(prefix)):
                continue
            if url.scheme and url.scheme not in ('http', 'https'):
                continue
            url_path = unquote(url.path)
            if url_path.startswith(prefix):
                target = root / url_path[len(prefix):]
            elif url_path.startswith('/'):
                # The deployed site is at a subpath, not the origin root.
                issues.append(f'{name}: outside site prefix: {ref}')
                continue
            else:
                target = path.parent / url_path if url_path else path
            target = target.resolve()
            if target.is_dir():
                target /= 'index.html'
            count += 1
            if not target.is_relative_to(root) or not target.is_file():
                issues.append(f'{name}: missing path: {ref}')
                continue
            fragment = unquote(url.fragment)
            dynamic = target in (root/'activity/index.html', root/'index.html') and fragment.startswith(('member=', 'analysis='))
            if fragment and target in pages and not dynamic and fragment not in pages[target].ids:
                issues.append(f'{name}: missing fragment: {ref}')
    if issues:
        raise ValueError('Public link audit failed:\n' + '\n'.join(issues[:50]))
    print(f'Public link audit: {len(pages)} HTML pages, {count} internal targets, no broken links or duplicate IDs')
    return len(pages), count
