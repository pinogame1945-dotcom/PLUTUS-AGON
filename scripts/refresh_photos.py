#!/usr/bin/env python3
"""Incremental portraits from Wikipedia/Wikidata + Wikimedia Commons.

Only publish individually identified, openly licensed raster images. The public
manifest and files are independent of the Diet session snapshots; the
operational state (public repository, not Pages) records retry/review decisions.
"""
import argparse
import datetime as dt
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from email.utils import parsedate_to_datetime

from lxml import html
from PIL import Image, ImageOps

from sources import ROOT, today_jst

WP="https://ja.wikipedia.org/w/api.php"
WD="https://www.wikidata.org/w/api.php"
WC="https://commons.wikimedia.org/w/api.php"
HOUSE={"衆議院":{"Q17506823","Q124800773"},"参議院":{"Q14552828"}}
UA="PLUTUS-AGON/1.0 (https://github.com/pinogame1945-dotcom/PLUTUS-AGON/issues; public Diet portraits)"
GROUP=re.compile(r'集合写真|集合写|記念撮影|記念写真|左から|右から|全員|group[ _-]?(photo|portrait|picture)|joint[ _-]?photo|\b(?:collage|montage|photomontage)\b|\bwith (?:other|members|president|prime minister|minister|senator)\b',re.I)
IMAGE_FILE=re.compile(r'^(?:images/)[0-9a-f]{64}\.webp$')
MEMBER_ID=re.compile(r'^(衆議院|参議院)-[a-f0-9]{12}$')
QID=re.compile(r'^Q[1-9][0-9]*$')
MAX_BYTES=12*1024*1024
PHOTO_DIM=384
RULES_VERSION=2
RETRY_ON_RULE_CHANGE={"identity_not_verified","no_unique_person_image","no_commons_download_url","image_unavailable"}
RETRY_BACKOFF=(15,30,60,120,120,120)
Image.MAX_IMAGE_PIXELS=25_000_000


class Deferred(Exception):
    """A request budget, temporary network error, or server limit stopped collection."""


def read(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(value,ensure_ascii=False,separators=(",",":"),sort_keys=True)+"\n",encoding="utf-8")
    os.replace(tmp,path)


def norm(value):
    return re.sub(r'\s+','',unicodedata.normalize("NFKC",value or "")).replace("_","")


def kana(value):
    return "".join(chr(ord(c)-0x60) if "ァ"<=c<="ヶ" else c for c in norm(value))


def identity(member):
    return {"name":norm(member["name"]),"kana":kana(member.get("kana")),"house":member["house"]}


def plain(value):
    if not value:return ""
    value=str(value)
    try:return " ".join(html.fromstring("<div>"+value+"</div>").text_content().split())
    except (ValueError,TypeError):return ""


def meta_value(info,key):
    return plain(info.get("extmetadata",{}).get(key,{}).get("value",""))


def claim_values(entity,prop):
    items=[c for c in entity.get("claims",{}).get(prop,[]) if c.get("rank")!="deprecated"]
    if prop=="P18" and any(c.get("rank")=="preferred" for c in items):
        items=[c for c in items if c.get("rank")=="preferred"]
    values=[]
    for c in items:
        value=c.get("mainsnak",{}).get("datavalue",{}).get("value")
        if isinstance(value,dict):value=value.get("id") or value.get("text") or value.get("time")
        if isinstance(value,str) and value not in values:values.append(value)
    return values


def member_names(member):
    n=norm(member["name"])
    match=re.fullmatch(r"([^\[\]]+)\[([^\[\]]+)\]",n)
    return list(dict.fromkeys([match[1],match[2]] if match else [n]))


def page_candidates(member):
    return list(dict.fromkeys(t for n in member_names(member)
                              for t in (n,n+" (政治家)",n+" ("+member["house"]+"議員)")))


def verify_identity(member,entity):
    if "Q5" not in claim_values(entity,"P31") or claim_values(entity,"P570"):
        return False
    if not HOUSE[member["house"]].intersection(claim_values(entity,"P39")):
        return False
    names=[entity.get("labels",{}).get("ja",{}).get("value","")]
    names += [a.get("value","") for a in entity.get("aliases",{}).get("ja",[])]
    if not set(member_names(member)).intersection(norm(n) for n in names):
        return False
    readings=claim_values(entity,"P1814")
    if readings and member.get("kana") and kana(member["kana"]) not in {kana(n) for n in readings}:
        return False
    return True


def choose_candidate(member,pages,entities):
    candidates={}
    for page in pages:
        qid=page.get("pageprops",{}).get("wikibase_item","")
        if not QID.fullmatch(qid) or "disambiguation" in page.get("pageprops",{}):continue
        e=entities.get(qid,{})
        if not verify_identity(member,e):continue
        candidates[qid]=e
    if len(candidates)!=1:
        return None,"ambiguous_identity" if len(candidates)>1 else "identity_not_verified"
    qid,e=next(iter(candidates.items()))
    images=claim_values(e,"P18")
    individual=[x for x in images if re.search(r'\.(?:jpe?g|png|webp)$',x,re.I) and not GROUP.search(x)]
    if images and not individual:return None,"image_not_individual_raster"
    images=individual
    # If the preferred P18 is not unique, accept a Wikipedia lead image only if
    # it is one of the same verified person's explicit Wikidata P18 statements.
    if len(images)>1:
        page_images={file_key(p.get("pageimage","")) for p in pages if p.get("pageprops",{}).get("wikibase_item")==qid}
        images=[x for x in images if file_key(x) in page_images]
    if len(images)!=1:return None,"no_unique_person_image"
    return {"wikidata_id":qid,"source_file":"File:"+images[0].removeprefix("File:")},None


def file_key(s):
    return unicodedata.normalize("NFC",s or "").replace("_"," ").strip().removeprefix("File:").casefold()


def resolve_titles(result,title):
    redirects={}
    for k in ("normalized","redirects"):
        for x in result.get("query",{}).get(k,[]):
            redirects[x["from"]]=x["to"]
    visited=set()
    while title in redirects and title not in visited:
        visited.add(title);title=redirects[title]
    return title


def find_pages(result,titles):
    pages={p.get("title"):p for p in result.get("query",{}).get("pages",[]) if "missing" not in p and "invalid" not in p}
    return [pages[resolved] for t in titles if (resolved:=resolve_titles(result,t)) in pages]


def eligible_license(info):
    """Allow only explicit CC BY, CC BY-SA, CC0 or public domain."""
    short=meta_value(info,"LicenseShortName")
    raw_url=meta_value(info,"LicenseUrl")
    author=meta_value(info,"Artist")
    attribution=meta_value(info,"Attribution")
    credit=meta_value(info,"Credit")
    restrictions=meta_value(info,"Restrictions")
    desc=meta_value(info,"ImageDescription")
    if restrictions or GROUP.search(desc) or GROUP.search(meta_value(info,"ObjectName")):
        return None,"restrictions_or_group_photo"
    u=urllib.parse.urlsplit(raw_url)
    cc=re.fullmatch(r"CC BY(-SA)? ([1-4]\.\d)(?: [A-Z]{2,4})?",short,re.I)
    cc_path=re.fullmatch(r'/licenses/(by(?:-sa)?)/([1-4]\.\d)(?:/[a-z0-9-]+)?/?',u.path,re.I)
    if cc:
        expected="by-sa" if cc[1] else "by"
        if u.scheme not in {"http","https"} or u.hostname!="creativecommons.org" or not cc_path or cc_path[1].lower()!=expected or cc_path[2]!=cc[2] or not (author or attribution):
            return None,"license_or_author_not_verified"
        license_url="https://creativecommons.org"+u.path
    elif re.fullmatch(r'CC0(?: 1\.0)?',short,re.I):
        if u.hostname!="creativecommons.org" or not re.fullmatch(r'/publicdomain/zero/1\.0/?',u.path):
            return None,"cc0_url_not_verified"
        license_url="https://creativecommons.org/publicdomain/zero/1.0/"
    elif short.casefold() in {"public domain","pd"} and meta_value(info,"Copyrighted").casefold()=="false":
        license_url="https://creativecommons.org/publicdomain/mark/1.0/"
    else:return None,"license_not_approved"
    return {"license":short,"license_url":license_url,"author":author or attribution or "著作者表示なし",
            "attribution":attribution,"credit":credit,"restrictions":restrictions,
            "title":meta_value(info,"ObjectName")},None


def allowed_url(url,image=False,allow_file_redirect=False):
    try:
        u=urllib.parse.urlsplit(url)
        if u.scheme!="https" or u.username or u.password or u.port not in (None,443):return False
    except (ValueError,TypeError,AttributeError):return False
    if image:
        if u.hostname=="upload.wikimedia.org" and u.path.startswith("/wikipedia/commons/"):return True
        # Only the Commons file redirect endpoint, and only as an initial image request.
        return (allow_file_redirect and u.hostname=="commons.wikimedia.org"
                and u.path.startswith("/wiki/Special:Redirect/file/") and u.query=="width=330")
    return u.hostname in {"ja.wikipedia.org","www.wikidata.org","commons.wikimedia.org"} and u.path=="/w/api.php"


def normalize_upload_url(url):
    if not isinstance(url,str) or not url:return None
    if url.startswith("//"):url="https:"+url
    elif url.startswith("http://"):url="https://"+url[7:]
    return url if allowed_url(url,True) else None


def download_urls(info,canonical):
    """Try the approved thumbnail, Commons' documented file redirect, then a small original."""
    urls=[normalize_upload_url(info.get("thumburl"))]
    if canonical.startswith("File:"):
        title=canonical.removeprefix("File:").replace(" ","_")
        urls.append("https://commons.wikimedia.org/wiki/Special:Redirect/file/"+urllib.parse.quote(title,safe="")+"?width=330")
    if isinstance(info.get("size"),int) and 0<info["size"]<=MAX_BYTES:
        urls.append(normalize_upload_url(info.get("url")))
    return list(dict.fromkeys(u for u in urls if u))


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        is_image=allowed_url(req.full_url,True,allow_file_redirect=True)
        if not allowed_url(newurl,is_image):
            raise ValueError("Unexpected redirect destination")
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def nonnegative_seconds(value):
    try:seconds=float(value)
    except (ValueError,TypeError,OverflowError):return 0
    return seconds if math.isfinite(seconds) and seconds>=0 else 0


def retry_after_seconds(value):
    if not value:return 0
    try:
        seconds=float(value)
        return nonnegative_seconds(seconds)
    except (ValueError,TypeError,OverflowError):
        try:
            return nonnegative_seconds((parsedate_to_datetime(value)-dt.datetime.now(dt.timezone.utc)).total_seconds())
        except (ValueError,TypeError,OverflowError):return 0


def retry_delay(attempt,retry_after=None,lag=None):
    # Treat Retry-After and reported lag as lower bounds, never as a cap.
    return max(RETRY_BACKOFF[attempt],retry_after_seconds(retry_after),nonnegative_seconds(lag))


class Client:
    def __init__(self,budget):
        self.deadline=time.monotonic()+budget
        self.opener=urllib.request.build_opener(SafeRedirect())
        self.requests=0
        self.last_retry_after=None

    def check(self):
        if self.deadline-time.monotonic()<5:raise Deferred("Time budget reached")

    def delay(self,seconds):
        if time.monotonic()+seconds+5>=self.deadline:
            raise Deferred(f"Server pause/time budget: {seconds}s")
        time.sleep(seconds)

    def retry(self,reason,endpoint,attempt,retry_after=None,lag=None):
        host=urllib.parse.urlsplit(endpoint).hostname
        if attempt>=len(RETRY_BACKOFF):
            raise Deferred(f"{reason} ({host}): retry limit reached; will resume")
        wait=retry_delay(attempt,retry_after,lag)
        print(f"{reason} ({host}): retry {attempt+1}/{len(RETRY_BACKOFF)} after {wait:g}s (budget remaining {max(0,self.deadline-time.monotonic()):.0f}s)",flush=True)
        self.delay(wait)

    def request(self,url,image=False):
        if not allowed_url(url,image,allow_file_redirect=image):raise ValueError("Unapproved URL")
        self.last_retry_after=None
        for attempt in range(len(RETRY_BACKOFF)+1):
            self.check()
            req=urllib.request.Request(url,headers={"User-Agent":UA,"Accept":"image/*" if image else "application/json"})
            try:
                self.requests+=1
                with self.opener.open(req,timeout=min(25,self.deadline-time.monotonic()-1)) as r:
                    if not allowed_url(r.geturl(),image):raise ValueError("Unexpected response host")
                    data=r.read(MAX_BYTES+1)
                    if len(data)>MAX_BYTES:raise ValueError("Response too large")
                    self.last_retry_after=r.headers.get("Retry-After")
                self.delay(.35)
                return data
            except urllib.error.HTTPError as e:
                if e.code==404 and image:return None
                if e.code in (429,503,502,504):
                    self.retry(f"HTTP {e.code}",url,attempt,retry_after=e.headers.get("Retry-After"))
                    continue
                if image and e.code in (400,403):return None
                raise Deferred(f"HTTP {e.code}: stopped and will resume") from e
            except (urllib.error.URLError,TimeoutError) as e:
                if attempt>=2:raise Deferred(f"Temporary request failure: {e}") from e
                self.delay(2**(attempt+1))
        raise Deferred("Request retry exhausted")

    def api(self,endpoint,**params):
        url=endpoint+"?"+urllib.parse.urlencode(dict(format="json",formatversion=2,maxlag=5,**params))
        for attempt in range(len(RETRY_BACKOFF)+1):
            try:result=json.loads(self.request(url))
            except (ValueError,TypeError) as e:raise Deferred(f"Invalid API result: {e}") from e
            if not result.get("error"):return result
            error=result["error"]
            if error.get("code") in ("maxlag","ratelimited","readonly"):
                self.retry(f"API {error['code']}",endpoint,attempt,retry_after=self.last_retry_after,lag=error.get("lag"))
                continue
            raise Deferred(f"API error: {error.get('code')} ({urllib.parse.urlsplit(endpoint).hostname})")
        raise Deferred("API retry exhausted")


def load_members(data):
    meta=read(data/"meta.json",None)
    if not meta:raise ValueError("Missing current member snapshot")
    members=[]
    for files in meta["files"].values():
        for name in files:members.extend(read(data/name,{})["members"])
    if len({m["id"] for m in members})!=len(members):raise ValueError("Duplicate roster IDs")
    if len(members)!=sum(meta["counts"]["roster"].values()):raise ValueError("Roster count mismatch")
    if not all(MEMBER_ID.fullmatch(m["id"]) and m["house"] in HOUSE for m in members):raise ValueError("Bad member identity")
    return members


def render_image(raw):
    if not raw:raise ValueError("Empty image")
    with Image.open(io.BytesIO(raw)) as original:
        if original.format not in {"JPEG","PNG","WEBP"} or getattr(original,"is_animated",False):
            raise ValueError("Not a static raster")
        if min(original.size)<64 or original.width*original.height>25_000_000 or original.width/original.height>2.1:
            raise ValueError("Unsupported dimensions")
        image=ImageOps.exif_transpose(original)
        image.thumbnail((PHOTO_DIM,PHOTO_DIM),Image.Resampling.LANCZOS)
        if image.mode not in {"RGB","RGBA"}:image=image.convert("RGBA" if "transparency" in image.info else "RGB")
        # No facial crop, compositing, or generative editing; preserve the full frame.
        buffer=io.BytesIO();image.save(buffer,"WEBP",quality=84,method=4)
    return buffer.getvalue()


def status_due(state,member,day):
    if state.get("identity")!=identity(member):return True
    if state.get("status") in RETRY_ON_RULE_CHANGE and state.get("rules_version",1)!=RULES_VERSION:return True
    try:return dt.date.fromisoformat(state["retry_after"])<=day
    except (KeyError,ValueError,TypeError):return True


def record(state,member,day,status,detail=None,retry=14):
    entry={"identity":identity(member),"status":status,"checked_at":day.isoformat(),"retry_after":(day+dt.timedelta(days=retry)).isoformat(),"rules_version":RULES_VERSION}
    if detail:entry.update(detail)
    state[member["id"]]=entry


def collect_batch(client,members,manifest,state,folder,day):
    titles=list(dict.fromkeys(t for m in members for t in page_candidates(m)))
    result={"query":{"pages":[],"normalized":[],"redirects":[]}}
    for start in range(0,len(titles),48):
        part=client.api(WP,action="query",titles="|".join(titles[start:start+48]),redirects=1,prop="pageprops|pageimages",ppprop="wikibase_item|disambiguation",piprop="name",pilicense="free",pilimit=50)
        for key in result["query"]:result["query"][key].extend(part.get("query",{}).get(key,[]))
    page_map={m["id"]:find_pages(result,page_candidates(m)) for m in members}
    ids=sorted({p.get("pageprops",{}).get("wikibase_item","") for pages in page_map.values() for p in pages if QID.fullmatch(p.get("pageprops",{}).get("wikibase_item",""))})
    entities={}
    for start in range(0,len(ids),30):
        data=client.api(WD,action="wbgetentities",ids="|".join(ids[start:start+30]),props="labels|aliases|claims",languages="ja")
        entities.update(data.get("entities",{}))
    decisions={}
    for m in members:decisions[m["id"]]=choose_candidate(m,page_map[m["id"]],entities)
    files=sorted({c["source_file"] for c,_ in decisions.values() if c})
    commons=client.api(WC,action="query",titles="|".join(files),redirects=1,prop="imageinfo",iiprop="url|size|mime|sha1|timestamp|extmetadata",iiurlwidth=330,iiextmetadatalanguage="en",iiextmetadatafilter="Artist|Attribution|Credit|Restrictions|ImageDescription|ObjectName|LicenseShortName|LicenseUrl|Copyrighted") if files else {}
    for m in members:
        client.check()
        mid=m["id"];cand,reason=decisions[mid]
        if not cand:
            manifest.pop(mid,None)
            record(state,m,day,reason,retry=14)
            continue
        pages=find_pages(commons,[cand["source_file"]])
        info=pages[0].get("imageinfo",[None])[0] if pages and pages[0].get("imageinfo") else None
        if not info:
            manifest.pop(mid,None);record(state,m,day,"commons_file_not_found",cand);continue
        canonical=pages[0]["title"]
        cand["source_file"]=canonical
        other_qids={c["wikidata_id"] for other,(c,_) in decisions.items() if other!=mid and c and file_key(c["source_file"])==file_key(canonical)}
        # Conflicts from earlier runs are retained in the operational ledger.
        other_qids.update(x.get("wikidata_id") for other,x in state.items() if other!=mid and file_key(x.get("source_file"))==file_key(canonical))
        if any(q and q!=cand["wikidata_id"] for q in other_qids):
            manifest.pop(mid,None);record(state,m,day,"shared_multi_person_image",cand,retry=30)
            for other,p in list(manifest.items()):
                if p.get("wikidata_id")!=cand["wikidata_id"] and file_key(p.get("source_file"))==file_key(canonical):
                    manifest.pop(other,None)
                    if other in state:state[other].update(status="shared_multi_person_image",retry_after=(day+dt.timedelta(days=30)).isoformat())
            continue
        lic,reason=eligible_license(info)
        if reason or info.get("mime") not in {"image/jpeg","image/png","image/webp"} or GROUP.search(canonical):
            manifest.pop(mid,None);record(state,m,day,reason or "image_not_individual_raster",cand,retry=30);continue
        # Do not show one source photo as two distinct politicians. A person who
        # moves between houses can retain the same verified Wikidata QID.
        collisions=[other for other,p in manifest.items() if other!=mid and p.get("wikidata_id")!=cand["wikidata_id"] and file_key(p["source_file"])==file_key(canonical)]
        if collisions:
            manifest.pop(mid,None);record(state,m,day,"shared_multi_person_image",cand,retry=30)
            for other in collisions:
                manifest.pop(other,None)
                if other in state:state[other].update(status="shared_multi_person_image",retry_after=(day+dt.timedelta(days=30)).isoformat())
            continue
        sha=info.get("sha1","")
        if not sha or not re.fullmatch(r'[a-zA-Z0-9]{20,64}',sha):
            manifest.pop(mid,None);record(state,m,day,"source_checksum_missing",cand);continue
        # Existing assets may be reused only when the source file revision matches.
        old=manifest.get(mid)
        path=old.get("local_path","") if old and old.get("source_sha1")==sha and old.get("wikidata_id")==cand["wikidata_id"] and file_key(old.get("source_file"))==file_key(canonical) else ""
        if not IMAGE_FILE.fullmatch(path) or not (folder/path).is_file():
            urls=download_urls(info,canonical)
            image=None
            for src in urls:
                try:
                    image=render_image(client.request(src,image=True))
                    break
                except (ValueError,OSError,Image.DecompressionBombError):
                    continue
            if image is None:
                record(state,m,day,"image_unavailable" if urls else "no_commons_download_url",{**cand,"download_routes":len(urls)},retry=3)
                # Preserve an existing verified asset only if the same identity/source revision is still valid.
                if not old or old.get("source_sha1")!=sha or old.get("wikidata_id")!=cand["wikidata_id"]:manifest.pop(mid,None)
                continue
            digest=hashlib.sha256(image).hexdigest()
            path=f"images/{digest}.webp"
            (folder/"images").mkdir(parents=True,exist_ok=True)
            dest=folder/path
            if not dest.exists():
                tmp=dest.with_suffix(".tmp");tmp.write_bytes(image);os.replace(tmp,dest)
        collisions=[other for other,p in manifest.items() if other!=mid and p.get("wikidata_id")!=cand["wikidata_id"] and p.get("local_path")==path]
        if collisions:
            manifest.pop(mid,None);record(state,m,day,"shared_multi_person_image",cand,retry=30)
            for other in collisions:
                manifest.pop(other,None)
                if other in state:state[other].update(status="shared_multi_person_image",retry_after=(day+dt.timedelta(days=30)).isoformat())
            continue
        source_url="https://commons.wikimedia.org/wiki/"+urllib.parse.quote(canonical.replace(" ","_"),safe=":/()")
        manifest[mid]={"member_id":mid,"identity":identity(m),**cand,**lic,
                       "source_url":source_url,"source_sha1":sha,"local_path":path,
                       "modifications":"縮小・WebP変換（トリミングなし）","review_status":"auto_verified",
                       "checked_at":day.isoformat()}
        record(state,m,day,"ready",cand,retry=90)


def validate(folder,manifest=None):
    if manifest is None:manifest=read(folder/"manifest.json",{"photos":{}})["photos"]
    for mid,p in manifest.items():
        if not MEMBER_ID.fullmatch(mid) or p["member_id"]!=mid or not QID.fullmatch(p["wikidata_id"]) or p["review_status"]!="auto_verified":
            raise ValueError(f"Invalid portrait identity: {mid}")
        path=p["local_path"]
        if not IMAGE_FILE.fullmatch(path) or not (folder/path).is_file():raise ValueError(f"Missing image: {mid}")
        if not p["source_url"].startswith("https://commons.wikimedia.org/wiki/File:") or not p["license_url"].startswith("https://creativecommons.org/") or not p["author"] or p.get("restrictions"):
            raise ValueError(f"Unverified portrait metadata: {mid}")
        digest=hashlib.sha256((folder/path).read_bytes()).hexdigest()
        if digest!=Path(path).stem:raise ValueError(f"Image checksum mismatch: {mid}")
    print(f"Validated {len(manifest)} cached portraits",flush=True)


def checkpoint(folder,state_path,manifest,state,members):
    validate(folder,manifest)
    active={m["id"] for m in members}
    counts={}
    for mid in active:
        status=state.get(mid,{}).get("status","pending")
        counts[status]=counts.get(status,0)+1
    content={"version":1,"photos":manifest,"current":{"members":len(active),"ready":sum(mid in manifest for mid in active),"status":counts}}
    write(folder/"manifest.json",content)
    write(state_path,{"version":1,"members":state})
    # Drop unreferenced optimized assets after the manifest is safely replaced.
    referenced={p["local_path"] for p in manifest.values()}
    for p in (folder/"images").glob("*.webp"):
        if "images/"+p.name not in referenced:p.unlink()


def refresh(data,folder,state_path,limit,budget):
    members=load_members(data);day=today_jst()
    manifest=read(folder/"manifest.json",{"photos":{}})["photos"]
    state=read(state_path,{"members":{}})["members"]
    # A matching hash/name alone is not enough if the official reading changes.
    for m in members:
        old=manifest.get(m["id"])
        if old and old.get("identity")!=identity(m):
            manifest.pop(m["id"]);state.pop(m["id"],None)
        if old and not (folder/old.get("local_path","")).is_file():
            manifest.pop(m["id"],None);state.pop(m["id"],None)
        if m["id"] not in manifest and state.get(m["id"],{}).get("status")=="ready":
            state.pop(m["id"],None)
    due=[m for m in members if status_due(state.get(m["id"],{}),m,day)]
    # Unchecked first; then longest-outstanding retry; keep old sessions' photos.
    due.sort(key=lambda m:(state.get(m["id"],{}).get("checked_at",""),m["id"]))
    due=due[:limit]
    client=Client(budget)
    done=0
    try:
        # Wikipedia titles are independently chunked to stay under API limits.
        for start in range(0,len(due),12):
            batch=due[start:start+12]
            collect_batch(client,batch,manifest,state,folder,day)
            done+=len(batch)
            checkpoint(folder,state_path,manifest,state,members)
            print(f"Processed {done}/{len(due)}; ready {sum(m['id'] in manifest for m in members)}; requests {client.requests}",flush=True)
    except Deferred as e:
        print(f"Collection paused safely: {e}",flush=True)
    finally:
        checkpoint(folder,state_path,manifest,state,members)
    print(f"Portraits ready for {sum(m['id'] in manifest for m in members)}/{len(members)} current members",flush=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--data-dir",type=Path,default=ROOT/"data")
    p.add_argument("--photo-dir",type=Path,default=ROOT/"photos")
    p.add_argument("--state-file",type=Path,default=ROOT/"photo-state.json")
    p.add_argument("--limit",type=int,default=1000)
    p.add_argument("--budget-seconds",type=int,default=1100)
    p.add_argument("--validate-only",action="store_true")
    a=p.parse_args()
    if a.validate_only:validate(a.photo_dir)
    else:refresh(a.data_dir,a.photo_dir,a.state_file,max(0,a.limit),max(5,a.budget_seconds))


if __name__=="__main__":main()
