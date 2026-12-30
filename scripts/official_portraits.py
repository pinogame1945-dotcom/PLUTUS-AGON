"""Independent, allowlisted official portrait acquisition from Kantei profiles.

Only curated individual pages with exact roster identity and an explicitly
observed raster URL are eligible; no generic search-result images.
"""
import datetime as dt
import hashlib
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from lxml import html

HOST = "https://www.kantei.go.jp"
POLICY = HOST + "/jp/terms.html"
LICENSE_URL = "https://www.digital.go.jp/resources/open_data/public_data_license_v1.0"
LICENSE = "公共データ利用規約（第1.0版）"
AUTHOR = "内閣官房"
ATTRIBUTION = "首相官邸ホームページ"
PROVIDER = "kantei_official"
RULES_VERSION = 2
MODIFICATIONS = "PLUTUS-AGONによる縮小・WebP変換（トリミングなし）"
PROFILE_RE = re.compile(r"/jp/[0-9]+(?:_[a-z]+)?/meibo(?:_[a-z]+)?/(?:daijin|fukudaijin|seimukan)/[a-z0-9_]+\.html")
IMAGE_RE = re.compile(r"/(?:jp/content/[a-zA-Z0-9_.-]+|contents/topics/[0-9]+_ext_[0-9]+_[0-9]+)\.(?:jpe?g|png|webp)", re.I)
EXCEPTION = re.compile(r"写真(?:提供|協力|出典)|撮影\s*[：:]|無断転載|転載禁止|著作権(?:者|は)|©|Ⓒ|copyright\s*[:：]", re.I)


class ReviewRequired(ValueError):
    """A page, identity, image, or license is not safe to accept automatically."""


def approved_url(url, pattern):
    parts = urllib.parse.urlsplit(url)
    return (parts.scheme == "https" and parts.netloc == "www.kantei.go.jp"
            and not parts.query and not parts.fragment and bool(pattern.fullmatch(parts.path)))


def verify_metadata(p):
    return (p.get("source_kind") == PROVIDER
            and approved_url(p.get("source_url", ""), PROFILE_RE)
            and approved_url(p.get("image_url", ""), IMAGE_RE)
            and p.get("source_file") == p.get("image_url")
            and p.get("policy_url") == POLICY and p.get("license_url") == LICENSE_URL
            and p.get("license") == LICENSE and p.get("author") == AUTHOR
            and p.get("attribution") == ATTRIBUTION and p.get("modifications") == MODIFICATIONS
            and bool(re.fullmatch(r"[a-f0-9]{40}", p.get("source_sha1", "")))
            and not p.get("restrictions"))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Registry URLs must still be served directly, not replaced by a new page.
        return None


class OfficialClient:
    def __init__(self, budget, ua):
        self.end = time.monotonic() + budget
        self.ua = ua
        self.opener = urllib.request.build_opener(NoRedirect())
        self.last = 0

    def get(self, url, image=False):
        if not (url == POLICY or approved_url(url, IMAGE_RE if image else PROFILE_RE)):
            raise ReviewRequired("URL outside official allowlist")
        time.sleep(max(0, .5 - (time.monotonic() - self.last)))
        remaining = self.end - time.monotonic()
        if remaining < 2:
            raise TimeoutError("official portrait budget exhausted")
        req = urllib.request.Request(url, headers={"User-Agent": self.ua,
            "Accept": "image/jpeg,image/png,image/webp" if image else "text/html"})
        self.last = time.monotonic()
        with self.opener.open(req, timeout=min(18, remaining)) as response:
            if response.geturl() != url:
                raise ReviewRequired("unexpected redirect")
            mime = response.headers.get_content_type()
            if mime not in ({"image/jpeg", "image/png", "image/webp"} if image else {"text/html", "application/xhtml+xml"}):
                raise ReviewRequired("unexpected content type")
            n = 12 * 1024 * 1024 if image else 3 * 1024 * 1024
            raw = response.read(n + 1)
            if not raw or len(raw) > n:
                raise ReviewRequired("response size outside bounds")
            return raw


def document(raw):
    # Current Kantei profiles use UTF-8; older pages declare their own encoding.
    try:
        return html.fromstring(raw)
    except (ValueError, TypeError) as e:
        raise ReviewRequired("invalid HTML") from e


def verify_policy(raw, r):
    doc = document(raw)
    content = r.norm(doc.text_content())
    if not all(x in content for x in ("PDL1.0", "内閣官房に帰属", "公共データ利用規約", "出典を記載", "編集・加工")):
        raise ReviewRequired("copyright policy changed; manual review required")
    if not any(a.startswith(LICENSE_URL) for a in doc.xpath("//a/@href")):
        raise ReviewRequired("PDL link missing")


def verify_profile(raw, entry, r):
    page, image = entry["source_url"], entry["image_url"]
    if not approved_url(page, PROFILE_RE) or not approved_url(image, IMAGE_RE):
        raise ReviewRequired("registry URL not allowed")
    who = entry["identity"]
    doc = document(raw)
    heads = doc.xpath("//h1")
    name, reading, house = who["name"], who["kana"], who["house"]
    if not reading or not any(r.norm(h.text_content()).split("(")[0] == name for h in heads):
        raise ReviewRequired("profile heading differs from roster")
    # The reading is present either in the old h1 or in the new title/profile.
    title = r.kana(" ".join(doc.xpath("//title/text()")))
    if reading not in title and not any(reading in r.kana(h.text_content()) for h in heads):
        raise ReviewRequired("profile reading differs from roster")
    main = doc.xpath("//main | //*[@id='main' or @id='contents' or @id='content']")
    scope = next((n for n in main if n.xpath(".//h1")), doc)
    content = r.norm(scope.text_content())
    if house not in content:
        raise ReviewRequired("profile chamber differs from roster")
    if "プロフィール" not in content and "略歴" not in content:
        raise ReviewRequired("not an individual biography")
    found = []
    for node in scope.xpath(".//img"):
        u = urllib.parse.urljoin(page, node.get("src", ""))
        if approved_url(u, IMAGE_RE):
            found.append((u, node))
    if {u for u, _ in found} != {image}:
        raise ReviewRequired("portrait source missing or ambiguous")
    # Inspect public photo attribution/exceptions in the individual profile, not
    # global footer boilerplate. Check alt and local figure/container captions.
    for _, node in found:
        alt = r.norm(node.get("alt", ""))
        if r.GROUP.search(alt) or EXCEPTION.search(alt):
            raise ReviewRequired("photo caption indicates a restriction or group")
        parent = node.getparent()
        if parent is not None and EXCEPTION.search(parent.text_content()):
            raise ReviewRequired("specific photo credit/restriction needs review")
    # Specific rights statements in the biography must not be silently ignored.
    if re.search(r"写真(?:提供|協力)|撮影\s*[：:]|転載禁止|無断転載", scope.text_content()):
        raise ReviewRequired("profile-specific rights note")
    return " ".join(doc.xpath("//title/text()")).strip()


def collect(r, data, folder, state_path, registry, budget=180, client=None):
    members = r.load_members(data)
    active = {m["id"]: m for m in members}
    manifest = r.read(folder / "manifest.json", {"photos": {}})["photos"]
    state = r.read(state_path, {"members": {}})["members"]
    day = r.today_jst()
    entries = r.read(registry, [])
    client = client or OfficialClient(budget, r.UA)
    due = []
    for entry in entries:
        mid = entry["member_id"]
        member = active.get(mid)
        if not member or entry["identity"] != r.identity(member):
            continue
        old = manifest.get(mid)
        if old and old.get("source_kind") != PROVIDER:
            continue
        attempt = state.get(mid, {}).get("official_attempt", {})
        if old and old.get("source_url") == entry["source_url"] and old.get("image_url") == entry["image_url"] and old.get("identity") == r.identity(member) and (folder / old["local_path"]).is_file() and not r.status_due(state.get(mid, {}), member, day):
            continue
        if not old and attempt.get("rules_version")==RULES_VERSION and attempt.get("source_url") == entry["source_url"] and attempt.get("image_url") == entry["image_url"] and attempt.get("retry_after", "") > day.isoformat():
            continue
        due.append((entry, member))
    if not due:
        print("Official portraits: no due candidates", flush=True)
        return
    try:
        verify_policy(client.get(POLICY), r)
    except (ReviewRequired, OSError, TimeoutError) as e:
        print(f"Official portraits deferred: policy unavailable or changed ({e})", flush=True)
        return
    ready = 0
    for entry, member in due:
        mid = member["id"]
        try:
            title = verify_profile(client.get(entry["source_url"]), entry, r)
            raw = client.get(entry["image_url"], image=True)
            image = r.render_image(raw)
            path = "images/" + hashlib.sha256(image).hexdigest() + ".webp"
            if any(p.get("local_path") == path for other, p in manifest.items() if other != mid):
                raise ReviewRequired("image duplicates another member")
            p = {"member_id": mid, "identity": r.identity(member),
                 "source_kind": PROVIDER, "candidate_method": "kantei_individual_profile",
                 "source_url": entry["source_url"], "image_url": entry["image_url"],
                 "source_file": entry["image_url"], "title": title, "policy_url": POLICY,
                 "license": LICENSE, "license_url": LICENSE_URL, "author": AUTHOR,
                 "attribution": ATTRIBUTION, "source_sha1": hashlib.sha1(raw).hexdigest(),
                 "local_path": path, "modifications": MODIFICATIONS,
                 "review_status": "auto_verified", "checked_at": day.isoformat()}
            if not verify_metadata(p):
                raise ReviewRequired("invalid provider metadata")
            dest = folder / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                tmp = dest.with_suffix(".tmp")
                tmp.write_bytes(image)
                os.replace(tmp, dest)
            manifest[mid] = p
            r.record(state, member, day, "ready", {"source_kind": PROVIDER,
                "source_url": entry["source_url"], "image_url": entry["image_url"]}, retry=90)
            ready += 1
            print(f"Official portrait ready: {member['name']}", flush=True)
        except (ReviewRequired, ValueError) as e:
            if manifest.get(mid, {}).get("source_kind") == PROVIDER:
                manifest.pop(mid, None)
                r.record(state, member, day, "official_review_required", retry=14)
            status = "review_required"
            print(f"Official portrait held: {member['name']}: {e}", flush=True)
        except (OSError, TimeoutError) as e:
            status = "deferred"
            print(f"Official portrait deferred: {member['name']}: {e}", flush=True)
        else:
            continue
        state.setdefault(mid, {})["official_attempt"] = {"status": status, "rules_version": RULES_VERSION,
            "source_url": entry["source_url"], "image_url": entry["image_url"],
            "checked_at": day.isoformat(), "retry_after": (day + dt.timedelta(days=3 if status == "deferred" else 14)).isoformat()}
    r.checkpoint(folder, state_path, manifest, state, members)
    print(f"Official portraits: {ready}/{len(due)} candidates accepted; {sum(mid in manifest for mid in active)}/{len(active)} total", flush=True)
