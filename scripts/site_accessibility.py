"""Check static accessibility contracts on every assembled HTML document."""
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

VOID = set("area base br col embed hr img input link meta param source track wbr".split())


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.elements = []
        self.labels = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        node = {"tag": tag, "attrs": attrs, "text": "", "labelled": any(n["tag"] == "label" for n in self.stack)}
        self.elements.append(node)
        if tag == "label" and attrs.get("for"):
            self.labels.add(attrs["for"])
        if tag == "img" and attrs.get("alt"):
            for parent in self.stack:
                parent["text"] += attrs["alt"]
        if tag not in VOID:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i]["tag"] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        for parent in self.stack:
            if parent["tag"] in ("a", "button", "label", "h1", "select"):
                parent["text"] += data


def audit(root: Path) -> int:
    failures, count = [], 0
    for path in sorted(root.rglob("*.html")):
        count += 1
        parser = Page()
        parser.feed(path.read_text(encoding="utf-8"))
        items = parser.elements
        tags = Counter(x["tag"] for x in items)
        rel = path.relative_to(root)
        main = next((x["attrs"] for x in items if x["tag"] == "main"), {})
        ids = {x["attrs"]["id"] for x in items if x["attrs"].get("id")}
        checks = {
            "language": any(x["tag"] == "html" and x["attrs"].get("lang") == "ja" for x in items),
            "main and h1": tags["main"] == tags["h1"] == 1,
            "focusable main": main.get("tabindex") == "-1" and bool(main.get("id")),
            "skip to main": any(x["tag"] == "a" and x["attrs"].get("href") == "#" + main.get("id", "") and
                                x["text"].strip().startswith("本文へ") for x in items),
        }
        for rule, ok in checks.items():
            if not ok:
                failures.append(f"{rel}: {rule}")
        for x in items:
            a, tag = x["attrs"], x["tag"]
            if tag == "img" and "alt" not in a:
                failures.append(f"{rel}: image has no alt")
            if tag in ("button", "input", "select", "textarea", "a") and (tag != "a" or a.get("href")) and a.get("type") != "hidden":
                named = (a.get("aria-label") or a.get("title") or x["text"].strip() or
                         (a.get("aria-labelledby") and all(i in ids for i in a["aria-labelledby"].split())) or
                         x["labelled"] or a.get("id") in parser.labels)
                if not named:
                    failures.append(f"{rel}: unnamed {tag} {a.get('id', a.get('href', ''))}")
    if failures:
        raise ValueError("Static accessibility checks failed:\n" + "\n".join(failures[:50]))
    print(f"Static accessibility audit: {count} HTML pages; language, main, skip link, control names and image alt passed")
    return count
