#!/usr/bin/env python3
"""NDL meeting collection and deterministic Japanese text extraction.

Full text and per-utterance token sequences are internal analysis inputs, never
public Pages data.  No LLM, no network during tokenization.
"""
from __future__ import annotations

import calendar
import datetime as dt
import gzip
import hashlib
import json
import math
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from email.utils import parsedate_to_datetime
from pathlib import Path

NDL_API = "https://kokkai.ndl.go.jp/api/meeting"
NDL_LIST = "https://kokkai.ndl.go.jp/api/meeting_list"
SOURCE = "https://kokkai.ndl.go.jp/api.html"
USER_AGENT = "PLUTUS-AGON/1.0 (Diet meeting analysis; https://github.com/pinogame1945-dotcom/PLUTUS-AGON)"
ISSUE_ID = re.compile(r"^[A-Za-z0-9]{21}$")
SPEECH_ID = re.compile(r"^[A-Za-z0-9]{21}_[0-9]{3,4}$")
STOP = frozenset("""こと もの ため よう ところ それ これ そこ こちら どこ
私 自分 我々 皆さん 皆様 方 何 一つ 二つ 一人 二人 以上 以下 以前 以後
今回 今後 今回 今 政府側 本日 ただいま 只今 先ほど 先程 先般 当該 当方
次 一同 お願い 皆 委員 議員 委員長 議長 答弁 質問 発言 お答え
承知 説明 指摘 意見 考え 認識 お話 御説明 御指摘 御意見 御質問
点 場合 形 部分 内容 対応 関係 状況 ものの ことから それぞれ
御理解 ご理解 先生 君 氏 本件 件 件数 ところで という なる する ある いる
おり ござい ございます ない 及び 並び ほか その他 等々 など いわゆる
円 万円 億円 兆円 年度 年間 日間 何年 何日
""".split())
TERM_ALIASES = {
    "附属": "付属", "取扱い": "取扱", "取り扱い": "取扱",
    "取り組み": "取組", "取組み": "取組", "行なう": "行う",
    "子供": "子ども", "こども": "子ども",
    "人工知能": "AI", "ａｉ": "AI",
}
ANALYSIS_VERSION = 1
CHAIR = re.compile(r"(?:議長|委員長|会長|座長|理事|幹事)$")
PROCEDURE = re.compile(
    r"これより.{0,15}(?:会議|委員会|審査|質疑)|会議を開き|会議を閉じ|"
    r"異議な[いし]|御異議|異議なし|異議ない|採決いたします|"
    r"休憩いたします|散会いたします|暫時休憩|議事日程|"
    r"発言を許します|質疑を行います|質疑を終局|速記を(?:止め|起こ)|"
    r"(?:君|委員|参考人)[。.]\s*$"
)
HEADER = re.compile(r"^\s*○[^\r\n\u3000]{1,100}[\u3000 \t]+")
STAGE = re.compile(r"〔[^〕]{0,150}(?:拍手|登壇|起立|退場|着席|笑声|発言する者|呼ぶ者)[^〕]{0,150}〕")
SEPARATORS = re.compile(r"[―─━═◇◆○●]{2,}")
TOKEN_RE = re.compile(r"[\u3040-\u30ff\u3400-\u9fffA-Za-z]")
SPLIT = re.compile(r"(?<=[。！？!?])|[\r\n]+")


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")


def month_ranges(start: dt.date, end: dt.date):
    if end < start:
        raise ValueError("date range reversed")
    date = start
    while date <= end:
        last = dt.date(date.year, date.month, calendar.monthrange(date.year, date.month)[1])
        stop = min(last, end)
        yield date, stop
        date = stop + dt.timedelta(days=1)


def seconds_from_header(value):
    if not value:
        return 0
    try:
        delay = float(value)
    except (ValueError, TypeError):
        try:
            delay = (parsedate_to_datetime(value) - dt.datetime.now(dt.timezone.utc)).total_seconds()
        except (ValueError, TypeError, OverflowError):
            return 0
    return max(0, delay) if math.isfinite(delay) else 0


class NDLClient:
    """Single sequential connection stream; leave >=3 seconds after each request."""
    def __init__(self, interval: float = 3.0):
        self.interval = max(3.0, interval)
        self.last_end = 0.0
        self.requests = 0
        self.wire_bytes = 0
        self.decoded_bytes = 0
        self.transfer_seconds = 0.0
        self.wait_seconds = 0.0

    def pause(self, seconds):
        if seconds > 0:
            before = time.monotonic()
            time.sleep(seconds)
            self.wait_seconds += time.monotonic() - before

    def page(self, params, *, listing=False):
        base = NDL_LIST if listing else NDL_API
        url = base + "?" + urllib.parse.urlencode({"recordPacking": "json", **params})
        for attempt in range(5):
            self.pause(self.last_end + self.interval - time.monotonic())
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json", "Accept-Encoding": "gzip"})
            before = time.monotonic()
            self.requests += 1
            retry_delay = 0
            try:
                with urllib.request.urlopen(req, timeout=90) as response:
                    if urllib.parse.urlsplit(response.geturl()).hostname != "kokkai.ndl.go.jp":
                        raise ValueError("Unexpected NDL redirect")
                    body = response.read(96 * 1024 * 1024 + 1)
                    if len(body) > 96 * 1024 * 1024:
                        raise ValueError("Unexpectedly large NDL response")
                    self.wire_bytes += len(body)
                    raw = gzip.decompress(body) if response.headers.get("Content-Encoding", "").lower() == "gzip" else body
                    self.decoded_bytes += len(raw)
                    result = json.loads(raw)
                    retry_delay = seconds_from_header(response.headers.get("Retry-After"))
                if "message" not in result:
                    return result
                if not re.search(r"混み合|19001", str(result.get("message"))):
                    raise ValueError(f"NDL API error: {result.get('message')}")
            except urllib.error.HTTPError as exc:
                if exc.code not in (429, 500, 502, 503, 504) or attempt == 4:
                    raise
                retry_delay = seconds_from_header(exc.headers.get("Retry-After"))
            except (urllib.error.URLError, TimeoutError):
                if attempt == 4:
                    raise
            finally:
                self.last_end = time.monotonic()
                self.transfer_seconds += self.last_end - before
            if attempt == 4:
                raise RuntimeError("NDL remains busy")
            delay = max(15 * 2**attempt, retry_delay)
            if delay > 600:
                raise RuntimeError("NDL requested a pause longer than 10 minutes; resume later")
            self.pause(delay)
        raise RuntimeError("NDL retry exhausted")


def iter_meetings(client, first: dt.date, last: dt.date, *, listing=False):
    """Validate each date partition, the pagination and stable record identities."""
    pos = 1
    total = None
    seen = set()
    while pos:
        result = client.page({"from": first.isoformat(), "until": last.isoformat(),
                              "startRecord": pos, "maximumRecords": 100 if listing else 10},
                             listing=listing)
        n = int(result["numberOfRecords"])
        records = result.get("meetingRecord") or []
        if total is not None and n != total:
            raise ValueError("NDL total changed during pagination; retry the date partition")
        total = n
        if n == 0 and pos == 1 and not records:
            break
        if int(result.get("numberOfReturn", len(records))) != len(records) or int(result.get("startRecord", pos)) != pos:
            raise ValueError("NDL pagination metadata mismatch")
        for rec in records:
            key = str(rec.get("issueID", ""))
            if not ISSUE_ID.fullmatch(key) or key in seen:
                raise ValueError(f"Invalid or duplicate NDL meeting ID: {key}")
            date = dt.date.fromisoformat(rec["date"])
            if not first <= date <= last:
                raise ValueError("NDL meeting returned outside partition")
            seen.add(key)
            yield rec
        new_pos = result.get("nextRecordPosition")
        if new_pos:
            if not records or int(new_pos) != pos + len(records):
                raise ValueError("NDL pagination did not advance correctly")
            pos = int(new_pos)
        else:
            pos = None
    if len(seen) != total:
        raise ValueError(f"NDL missing meeting records: {len(seen)}/{total}")


def normalize_term(value):
    value = unicodedata.normalize("NFKC", value or "").strip()
    if value.isascii():
        value = value.upper()
    value = TERM_ALIASES.get(value, value)
    if len(value) < 2 or len(value) > 40 or value in STOP or not TOKEN_RE.search(value):
        return None
    return value


def clean_speech(speech):
    if not speech.get("speaker") or speech.get("speaker") == "会議録情報" or speech.get("speechOrder") in (0, "0"):
        return "", "metadata"
    body = HEADER.sub("", speech.get("speech") or "", count=1)
    body = STAGE.sub(" ", body)
    body = SEPARATORS.sub(" ", body)
    body = unicodedata.normalize("NFKC", body).strip()
    position = speech.get("speakerPosition") or ""
    # Keep substantive chair statements; suppress short formulaic interventions.
    if CHAIR.search(position) and len(body) <= 200 and PROCEDURE.search(body):
        return "", "procedure"
    if not body:
        return "", "empty"
    return body, None


def chunks(body, max_chars=3500):
    """Split before tokenizer byte limits, keeping ordinary sentences together."""
    for segment in SPLIT.split(body):
        segment = segment.strip()
        if not segment:
            continue
        for offset in range(0, len(segment), max_chars):
            yield segment[offset:offset + max_chars]


class SudachiTerms:
    def __init__(self):
        from sudachipy import dictionary, tokenizer
        self.engine = dictionary.Dictionary().create()
        self.mode = tokenizer.Tokenizer.SplitMode.C

    def __call__(self, body):
        for part in chunks(body):
            words = []
            for item in self.engine.tokenize(part, self.mode):
                pos = item.part_of_speech()
                if pos[0] != "名詞" or pos[1] == "数詞" or (pos[1] == "固有名詞" and pos[2] == "人名"):
                    continue
                term = normalize_term(item.normalized_form())
                if term is not None:
                    words.append(term)
            if words:
                yield words


def analyze_meeting(meeting, tokenizer):
    """Return non-public speech-level tokens with source IDs, no text."""
    excluded = Counter()
    rows = []
    seen = set()
    if meeting.get("imageKind") != "会議録":
        return {"version": ANALYSIS_VERSION, "issueID": meeting["issueID"],
                "date": meeting["date"], "session": meeting["session"],
                "nameOfHouse": meeting["nameOfHouse"], "nameOfMeeting": meeting["nameOfMeeting"],
                "meetingURL": meeting.get("meetingURL"), "excluded": {"non_meeting": len(meeting.get("speechRecord") or [])}, "speeches": []}
    for speech in meeting.get("speechRecord") or []:
        sid = str(speech.get("speechID", ""))
        if not SPEECH_ID.fullmatch(sid) or not sid.startswith(meeting["issueID"] + "_") or sid in seen:
            raise ValueError(f"Invalid or duplicate NDL speech ID: {sid}")
        seen.add(sid)
        body, reason = clean_speech(speech)
        if reason:
            excluded[reason] += 1
            continue
        segments = list(tokenizer(body))
        if not segments:
            excluded["no_terms"] += 1
            continue
        rows.append({"speechID": sid, "speaker": speech["speaker"], "speakerYomi": speech.get("speakerYomi"),
                     "speakerGroup": speech.get("speakerGroup"), "speakerRole": speech.get("speakerRole"),
                     "speakerPosition": speech.get("speakerPosition"), "speechURL": speech.get("speechURL"),
                     "updateTime": speech.get("updateTime"), "chars": len(body), "segments": segments})
    return {"version": ANALYSIS_VERSION, "issueID": meeting["issueID"],
            "date": meeting["date"], "session": meeting["session"], "nameOfHouse": meeting["nameOfHouse"],
            "nameOfMeeting": meeting["nameOfMeeting"], "meetingURL": meeting.get("meetingURL"),
            "excluded": dict(excluded), "speeches": rows}


def archive_bytes(value):
    raw = compact(value)
    return raw, gzip.compress(raw, compresslevel=6, mtime=0)


def write_atomic(path: Path, content: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(content)
    tmp.replace(path)


def rate(count, tokens):
    return round(10000 * count / tokens, 3) if tokens else None
