"""Shared source access and session discovery for the daily refresh."""
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

from lxml import html

ROOT = pathlib.Path(__file__).resolve().parents[1]
CACHE = pathlib.Path(os.environ.get("AGON_CACHE_DIR", ROOT / ".cache"))
DATA = pathlib.Path(os.environ.get("AGON_DATA_DIR", ROOT / "data"))
SESSIONS_URL = "https://www.shugiin.go.jp/Internet/itdb_annai.nsf/html/statics/shiryo/kaiki.htm"
CLB_INDEX = "https://www.clb.go.jp/recent-laws/"
UPPER_INDEX = "https://www.sangiin.go.jp/japanese/kon_kokkaijyoho/index.html"


def today_jst():
    return dt.datetime.now(ZoneInfo("Asia/Tokyo")).date()


def japanese_date(value):
    value = unicodedata.normalize("NFKC", value or "")
    m = re.search(r"(令和|平成|昭和|大正|明治)\s*(元|\d+)\s*年\s*(\d+)\s*月\s*(\d+)\s*日", value)
    if not m:
        return None
    offset = {"令和": 2018, "平成": 1988, "昭和": 1925, "大正": 1911, "明治": 1867}
    return dt.date(offset[m[1]] + (1 if m[2] == "元" else int(m[2])), int(m[3]), int(m[4]))


def normalize(value):
    return unicodedata.normalize("NFKC", value or "")


def node_text(element):
    return " ".join(element.text_content().split())


def get(url):
    """Use a run-local cache; production never reuses yesterday's HTML."""
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / (hashlib.sha256(url.encode()).hexdigest() + ".html")
    if not path.exists():
        if os.environ.get("AGON_OFFLINE") == "1":
            raise FileNotFoundError(f"Offline fixture missing: {url}")
        for attempt in range(3):
            try:
                with urllib.request.urlopen(url, timeout=25) as response:
                    raw = response.read()
                if not raw:
                    raise ValueError(f"Empty source: {url}")
                path.write_bytes(raw)
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)
        time.sleep(.4)
    raw = path.read_bytes()
    try:
        decoded = raw.decode("utf-8")
    except UnicodeDecodeError:
        decoded = raw.decode("cp932", errors="replace")
    return html.fromstring(decoded)


def parse_sessions(doc, today):
    sessions = []
    for row in doc.xpath("//tr"):
        cells = row.xpath("./th|./td")
        if len(cells) < 3:
            continue
        number = re.search(r"第\s*(\d+)\s*回", normalize(node_text(cells[0])))
        start = japanese_date(node_text(cells[1]))
        if not number or not start or start > today:
            continue
        end = japanese_date(node_text(cells[2]))
        if end and end < start:
            raise ValueError(f"Invalid session range: {number[1]}")
        # Do not include future meetings, even when a scheduled closing date is shown.
        sessions.append({"session": int(number[1]), "from": start.isoformat(),
                         "until": min(end or today, today).isoformat(),
                         "asOf": today.isoformat(),
                         "scheduledEnd": end.isoformat() if end else None})
    if not sessions:
        raise ValueError("No valid Diet sessions found in official session table")
    return max(sessions, key=lambda s: s["session"])


def find_clb_url(doc, session):
    for a in doc.xpath("//a[@href]"):
        label = normalize(node_text(a))
        href = a.get("href")
        if re.search(rf"第\s*{session}\s*回(?:国会での内閣提出法律案)?$", label) and "diet_bill" in href:
            return urllib.parse.urljoin(CLB_INDEX, href)
    return None


def discover(today=None):
    today = today or today_jst()
    scope = parse_sessions(get(SESSIONS_URL), today)
    scope["sessionSource"] = SESSIONS_URL
    # The cabinet legislation list has opaque CMS IDs, not predictable session URLs.
    scope["clb"] = find_clb_url(get(CLB_INDEX), scope["session"])
    return scope


def load_scope():
    path = os.environ.get("AGON_SCOPE_FILE")
    if not path:
        raise RuntimeError("Use scripts/refresh.py to set one consistent session for all collectors")
    scope = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    s, start, until, as_of = (scope[k] for k in ("session", "from", "until", "asOf"))
    if type(s) is not int or s < 1 or not dt.date.fromisoformat(start) <= dt.date.fromisoformat(until) <= dt.date.fromisoformat(as_of):
        raise ValueError("Invalid session scope")
    return scope


def check_session(doc, session, url):
    # Explicit session labels on session-specific indexes prevent mixing adjacent sessions.
    headings = " ".join([doc.xpath("string(//title)")] + [node_text(e) for e in doc.xpath("//h1|//h2")])
    if not re.search(rf"第\s*{session}\s*回", normalize(headings)):
        raise ValueError(f"Source is not explicitly for session {session}: {url}")
