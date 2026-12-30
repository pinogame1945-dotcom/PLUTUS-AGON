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
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from email.utils import parsedate_to_datetime

from lxml import html
from PIL import Image, ImageOps

from sources import ROOT, today_jst
import official_portraits as official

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
RULES_VERSION=4
# Only retry affected unresolved states once per rule revision, not ready assets.
RETRY_ON_RULE_CHANGE={"identity_not_verified","no_unique_person_image","no_commons_download_url","image_unavailable",
    "cc0_url_not_verified","license_or_author_not_verified","license_not_approved","restrictions_or_group_photo"}
RETRY_PRIORITY={"cc0_url_not_verified":0,"image_unavailable":1,"no_commons_download_url":1,
    "license_or_author_not_verified":2,"identity_not_verified":3,"restrictions_or_group_photo":4,
    "license_not_approved":5,"personality_rights_review":6,"no_unique_person_image":7}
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


def verified_people(member,pages,entities):
    candidates={}
    for page in pages:
        qid=page.get("pageprops",{}).get("wikibase_item","")
        if not QID.fullmatch(qid) or "disambiguation" in page.get("pageprops",{}):continue
        e=entities.get(qid,{})
        if not verify_identity(member,e):continue
        candidates[qid]=e
    return candidates


def search_verified_people(client,member,pages,entities):
    """Find exact roster identities missed by Wikipedia title resolution.

    Wikidata search results are only hints. Continue to require the same
    human/name/reading/house checks and reject multiple verified identities.
    """
    ids=[]
    for name in member_names(member):
        result=client.api(WD,action="wbsearchentities",search=name,language="ja",type="item",limit=8)
        ids.extend(row["id"] for row in result.get("search",[]) if isinstance(row.get("id"),str) and QID.fullmatch(row["id"]))
    ids=list(dict.fromkeys(ids))
    if not ids:return
    data=client.api(WD,action="wbgetentities",ids="|".join(ids),props="labels|aliases|claims|sitelinks",languages="ja|en")
    entities.update(data.get("entities",{}))
    present={p.get("pageprops",{}).get("wikibase_item") for p in pages}
    for qid in ids:
        if qid not in present and verify_identity(member,entities.get(qid,{})):
            pages.append({"pageprops":{"wikibase_item":qid}})


def choose_candidate(member,pages,entities):
    candidates=verified_people(member,pages,entities)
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
    if GROUP.search(desc) or GROUP.search(meta_value(info,"ObjectName")):
        return None,"restrictions_or_group_photo"
    # A general personality-rights notice is not a copyright license failure.
    # Keep it in a distinct review queue; do not automatically publish it.
    if restrictions:
        if re.fullmatch(r"personality(?: rights)?(?: warning)?[.]?",restrictions,re.I):
            return None,"personality_rights_review"
        return None,"restrictions_or_group_photo"
    try:
        u=urllib.parse.urlsplit(raw_url)
        trusted=(u.scheme in {"http","https"} and u.hostname=="creativecommons.org" and not u.username
                 and not u.password and u.port in (None,443 if u.scheme=="https" else 80) and not u.query and not u.fragment)
    except ValueError:
        u=urllib.parse.urlsplit("");trusted=False
    # Commons uses localized deed URLs e.g. /publicdomain/zero/1.0/deed.en.
    # Permit only recognized deed/legalcode suffixes on the actual CC host.
    path=re.sub(r'/(?:deed|legalcode)(?:\.[a-z][a-z0-9-]*)?/?$', '/', u.path, flags=re.I)
    cc=re.fullmatch(r"CC BY(-SA)? (1\.0|2\.0|2\.5|3\.0|4\.0)(?: ([A-Z]{2,8}))?",short,re.I)
    cc_path=re.fullmatch(r'/licenses/(by(?:-sa)?)/(1\.0|2\.0|2\.5|3\.0|4\.0)(?:/([a-z]{2,8}))?/?',path,re.I)
    if cc:
        expected="by-sa" if cc[1] else "by"
        if not trusted or not cc_path or cc_path[1].lower()!=expected or cc_path[2]!=cc[2] or (cc[3] and (cc_path[3] or "").lower()!=cc[3].lower()) or not (author or attribution):
            return None,"license_or_author_not_verified"
        license_url="https://creativecommons.org"+path.rstrip("/")+"/"
    elif re.fullmatch(r'CC0(?: 1\.0)?',short,re.I):
        if not trusted or not re.fullmatch(r'/publicdomain/zero/1\.0/?',path):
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
        if u.hostname=="thumb.wikimedia.org" and u.path.startswith("/wikipedia/commons/thumb/"):return True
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
    status=state.get("status")
    version=state.get("rules_version",1)
    if status in RETRY_ON_RULE_CHANGE and (not isinstance(version,int) or version<RULES_VERSION):return True
    try:return dt.date.fromisoformat(state["retry_after"])<=day
    except (KeyError,ValueError,TypeError):return True


def record(state,member,day,status,detail=None,retry=14):
    entry={"identity":identity(member),"status":status,"checked_at":day.isoformat(),"retry_after":(day+dt.timedelta(days=retry)).isoformat(),"rules_version":RULES_VERSION}
    if detail:entry.update(detail)
    state[member["id"]]=entry


# Secondary discovery uses a verified person's QID, NOT visual recognition.
# Commons structured data: haswbstatement:P180=QID; MediaInfo M<pageid>.
FALLBACK_GROUP_TITLE=re.compile(r"\b(?:and|with|alongside|et al)\b|[&＆]|左から|右から|集合写真",re.I)
PORTRAIT_AFFIXES=re.compile(
    r"(?:[0-9]+|official|portrait|profile|photo|picture|headshot|cropped|crop|"
    r"japan|japanese|politician|minister|of|the|memberofparliament|memberofthehouseofrepresentatives|"
    r"houseofrepresentatives|houseofcouncillors|"
    r"衆議院議員|参議院議員|国会議員|衆議院|参議院|議員|氏|大臣|"
    r"公式|肖像|顔写真|写真|撮影|年|月|日|頃|版|切り抜き|トリミング)*",re.I)
RASTER_TITLE=re.compile(r"\.(?:jpe?g|png|webp)$",re.I)
OFFICIAL_ROLE_SUFFIX=re.compile(
    r"(?:parliamentaryvice|seniorvice|vice|state|deputy)?minister(?:of|for)"
    r"(?:foreignaffairs|finance|justice|defense|defence|economytradeandindustry|"
    r"landinfrastructuretransportandtourism|theenvironment|environment|healthlabourandwelfare|"
    r"educationculturesports scienceandtechnology|internalaffairsandcommunications|"
    r"agricultureforestryandfisheries|digitaltransformation|reconstruction|disastermanagement|"
    r"specialmissions|cabinetoffice)(?:[0-9]{4})?(?:cropped[0-9]*)?".replace(" ",""),re.I)
COMMONS_METADATA="Artist|Attribution|Credit|Restrictions|ImageDescription|ObjectName|LicenseShortName|LicenseUrl|Copyrighted"


def candidate_filename(value):
    if not isinstance(value,str):return None
    title="File:"+value.removeprefix("File:").strip()
    if len(title)>250 or "|" in title or not RASTER_TITLE.search(title) or GROUP.search(title):
        return None
    return title


def label_key(value):
    normalized=unicodedata.normalize("NFKC",value or "").casefold()
    return "".join(c for c in normalized if c.isalnum())


def verified_names(member,entity):
    names=member_names(member)
    for lang in ("ja","en"):
        label=entity.get("labels",{}).get(lang,{}).get("value")
        if label:names.append(label)
        names.extend(alias.get("value","") for alias in entity.get("aliases",{}).get(lang,[]))
    return list(dict.fromkeys(name for name in names if isinstance(name,str) and len(label_key(name))>=2
        and (not name.isascii() or len(re.findall(r"[A-Za-z]+",name))>=2)))


def portrait_title_match(title,names):
    """Exact personal name with only portrait/date/title affixes, not substring guesses."""
    stem=RASTER_TITLE.sub("",title.removeprefix("File:"))
    key=label_key(stem)
    for name in names:
        subject=label_key(name)
        if not subject:continue
        index=key.find(subject)
        if index<0:continue
        before,after=key[:index],key[index+len(subject):]
        if PORTRAIT_AFFIXES.fullmatch(before) and (PORTRAIT_AFFIXES.fullmatch(after) or OFFICIAL_ROLE_SUFFIX.fullmatch(after)):return True
    return False


def title_mentions_name(title,names):
    key=label_key(RASTER_TITLE.sub("",title.removeprefix("File:")))
    return any(label_key(name) and label_key(name) in key for name in names)


def person_categories(entity):
    cats=claim_values(entity,"P373")
    link=entity.get("sitelinks",{}).get("commonswiki",{}).get("title","")
    if link.startswith("Category:"):cats.append(link)
    return list(dict.fromkeys("Category:"+c.removeprefix("Category:").strip() for c in cats
        if isinstance(c,str) and c.strip() and "|" not in c and len(c)<240))[:2]


def depictions(entity):
    """Non-deprecated structured depicts statements; unknown values are conflicts."""
    if not isinstance(entity,dict):return set(),False
    props=entity.get("statements") or entity.get("claims") or {}
    values=set();unknown=False
    for claim in props.get("P180",[]):
        if claim.get("rank")=="deprecated":continue
        v=claim.get("mainsnak",{}).get("datavalue",{}).get("value")
        q=v.get("id") if isinstance(v,dict) else None
        if not q and isinstance(v,dict) and isinstance(v.get("numeric-id"),int) and v["numeric-id"]>0:
            q="Q"+str(v["numeric-id"])
        if not isinstance(q,str) or not QID.fullmatch(q):unknown=True
        else:values.add(q)
    return values,unknown


def fallback_rank(page,info,media,qid,names,evidence,categories):
    """Return an evidence-based safe candidate, or a review-only reason."""
    title=page.get("title","")
    if not candidate_filename(title) or FALLBACK_GROUP_TITLE.search(title):
        return None,"group_or_non_raster_title"
    lic,reason=eligible_license(info)
    if reason:return None,reason
    if info.get("mime") not in {"image/jpeg","image/png","image/webp"}:
        return None,"image_not_individual_raster"
    if not re.fullmatch(r"[a-zA-Z0-9]{20,64}",info.get("sha1","")):
        return None,"source_checksum_missing"
    depicted,unknown=depictions(media)
    if unknown or depicted-{qid}:return None,"conflicting_or_unknown_depicts"
    exact=portrait_title_match(title,names)
    named=title_mentions_name(title,names)
    direct_depicts=depicted=={qid}
    catkeys={file_key(c.removeprefix("Category:")) for c in categories}
    filecats={file_key(c.get("title","").removeprefix("Category:")) for c in page.get("categories",[])}
    category="person_category" in evidence or bool(catkeys&filecats)
    lead="wikipedia_lead" in evidence
    p18="wikidata_p18" in evidence
    width,height=info.get("width"),info.get("height")
    portrait_shape=(isinstance(width,int) and isinstance(height,int) and min(width,height)>=64 and width<=height*1.3)
    # A P180 singleton is useful subject evidence, but does not alone prove
    # the scene has only that person. Require an additional subject cue.
    if p18 and (direct_depicts or exact):
        method="alternate_wikidata_p18"
        score=100
    elif direct_depicts and (named or lead or category):
        method="commons_depicts"
        score=90
    elif exact and portrait_shape and (lead or category):
        method="wikipedia_lead_verified_title" if lead else "commons_person_category"
        score=75
    else:return None,"insufficient_individual_evidence"
    # Extra caution for unusually wide images even when their filename matches.
    if isinstance(width,int) and isinstance(height,int) and (min(width,height)<64 or width>height*1.65):
        return None,"non_portrait_dimensions"
    return (score+10*direct_depicts+5*exact+3*portrait_shape,method),None


def discover_candidate(client,member,pages,qid,entity,exclude_files=()):
    """Progressively widen discovery for a verified person with no unique P18.

    Every candidate stays on Commons, requires verified license metadata and
    corroborated subject evidence. Search hits alone are never published.
    """
    names=verified_names(member,entity);categories=person_categories(entity)
    excluded={file_key(name) for name in exclude_files}
    hints={};checked=set();review=[];rejections={}
    stats={"routes":[],"candidates":0,"checked":0,"rejected":rejections}
    def add(value,evidence):
        title=candidate_filename(value)
        if not title:return
        key=file_key(title)
        if key in excluded:return
        if key not in hints:hints[key]={"title":title,"evidence":set()}
        hints[key]["evidence"].add(evidence)
    def reject(title,reason):
        rejections[reason]=rejections.get(reason,0)+1
        if len(review)<5:review.append({"file":title,"reason":reason})
    def probe():
        # Prioritize specific titles, and probe in bounded batches to avoid
        # excessively long API URLs. Review all discovered candidates if none
        # in the higher-priority batch qualifies.
        pending=[v for k,v in hints.items() if (k,tuple(sorted(v["evidence"]))) not in checked]
        pending.sort(key=lambda h:(-int(portrait_title_match(h["title"],names)),
                                   -int(bool(h["evidence"]&{"wikidata_p18","wikipedia_lead","depicts_search"})),
                                   file_key(h["title"])))
        for offset in range(0,len(pending),16):
            chunk=pending[offset:offset+16]
            query=client.api(WC,action="query",titles="|".join(v["title"] for v in chunk),redirects=1,
                prop="imageinfo|categories",cllimit=30,iiprop="url|size|mime|sha1|timestamp|extmetadata",
                iiurlwidth=330,iiextmetadatalanguage="en",iiextmetadatafilter=COMMONS_METADATA)
            found=[]
            for h in chunk:
                checked.add((file_key(h["title"]),tuple(sorted(h["evidence"]))))
                matched=find_pages(query,[h["title"]])
                if not matched or not matched[0].get("imageinfo"):
                    reject(h["title"],"commons_file_not_found");continue
                page=matched[0];info=page["imageinfo"][0]
                if file_key(page["title"]) in excluded:continue
                # Validate cheap checks before requesting MediaInfo.
                _,reason=eligible_license(info)
                if reason:reject(page["title"],reason);continue
                if GROUP.search(page["title"]) or FALLBACK_GROUP_TITLE.search(page["title"]):
                    reject(page["title"],"group_or_non_raster_title");continue
                found.append((h,page,info))
            ids=list(dict.fromkeys("M"+str(p["pageid"]) for _,p,_ in found if isinstance(p.get("pageid"),int) and p["pageid"]>0))
            media={}
            for start in range(0,len(ids),20):
                docs=client.api(WC,action="wbgetentities",ids="|".join(ids[start:start+20]),languages="ja|en")
                media.update(docs.get("entities",{}))
            good=[]
            for h,page,info in found:
                evidence=h["evidence"]
                rank,reason=fallback_rank(page,info,media.get("M"+str(page.get("pageid")),{}),qid,names,evidence,categories)
                if not rank:reject(page["title"],reason);continue
                good.append((rank[0],file_key(page["title"]),{"wikidata_id":qid,"source_file":page["title"],
                             "candidate_method":rank[1]}))
            if good:
                return sorted(good,key=lambda row:(-row[0],row[1]))[0][2]
        return None
    for image in claim_values(entity,"P18"):add(image,"wikidata_p18")
    for p in pages:
        if p.get("pageprops",{}).get("wikibase_item")==qid and "disambiguation" not in p.get("pageprops",{}):
            add(p.get("pageimage"),"wikipedia_lead")
    stats["routes"].append("alternate_p18_or_lead")
    selected=probe()
    if not selected:
        stats["routes"].append("commons_depicts")
        result=client.api(WC,action="query",list="search",srsearch="haswbstatement:P180="+qid,srnamespace=6,srlimit=20)
        for row in result.get("query",{}).get("search",[]):add(row.get("title"),"depicts_search")
        if categories:
            stats["routes"].append("commons_person_category")
            for category in categories:
                result=client.api(WC,action="query",list="categorymembers",cmtitle=category,cmtype="file",cmlimit=30)
                for row in result.get("query",{}).get("categorymembers",[]):add(row.get("title"),"person_category")
        selected=probe()
    if not selected:
        # Name searches are discovery only, not identity evidence. Use the
        # official Japanese name and a Wikidata Latin label when available.
        stats["routes"].append("exact_name_search")
        terms=member_names(member)[:1]
        en=entity.get("labels",{}).get("en",{}).get("value")
        if isinstance(en,str) and en in names:terms.append(en)
        for term in dict.fromkeys(terms):
            if '"' in term or "|" in term or len(term)>100:continue
            result=client.api(WC,action="query",list="search",srsearch='intitle:"'+term+'"',srnamespace=6,srlimit=15)
            for row in result.get("query",{}).get("search",[]):add(row.get("title"),"name_search")
        selected=probe()
    stats["candidates"]=len(hints);stats["checked"]=len({k for k,_ in checked})
    if review:stats["review_candidates"]=review
    return selected,stats


def collect_batch(client,members,manifest,state,folder,day,preserve_existing=False):
    titles=list(dict.fromkeys(t for m in members for t in page_candidates(m)))
    result={"query":{"pages":[],"normalized":[],"redirects":[]}}
    for start in range(0,len(titles),48):
        part=client.api(WP,action="query",titles="|".join(titles[start:start+48]),redirects=1,prop="pageprops|pageimages",ppprop="wikibase_item|disambiguation",piprop="name",pilicense="free",pilimit=50)
        for key in result["query"]:result["query"][key].extend(part.get("query",{}).get(key,[]))
    page_map={m["id"]:find_pages(result,page_candidates(m)) for m in members}
    ids=sorted({p.get("pageprops",{}).get("wikibase_item","") for pages in page_map.values() for p in pages if QID.fullmatch(p.get("pageprops",{}).get("wikibase_item",""))})
    entities={}
    for start in range(0,len(ids),30):
        data=client.api(WD,action="wbgetentities",ids="|".join(ids[start:start+30]),props="labels|aliases|claims|sitelinks",languages="ja|en")
        entities.update(data.get("entities",{}))
    decisions={};fallback_details={}
    for m in members:
        mid=m["id"]
        cand,reason=choose_candidate(m,page_map[mid],entities)
        if reason=="identity_not_verified" and mid not in manifest:
            search_verified_people(client,m,page_map[mid],entities)
            cand,reason=choose_candidate(m,page_map[mid],entities)
        if reason=="no_unique_person_image":
            people=verified_people(m,page_map[mid],entities)
            if len(people)==1:
                qid,entity=next(iter(people.items()))
                cand,stats=discover_candidate(client,m,page_map[mid],qid,entity)
                fallback_details[mid]={"wikidata_id":qid,"candidate_search":stats}
                if cand:
                    reason=None
                    print(f"Additional portrait candidate: {mid} {cand['candidate_method']}",flush=True)
        decisions[mid]=(cand,reason)
    files=sorted({c["source_file"] for c,_ in decisions.values() if c})
    commons=client.api(WC,action="query",titles="|".join(files),redirects=1,prop="imageinfo",iiprop="url|size|mime|sha1|timestamp|extmetadata",iiurlwidth=330,iiextmetadatalanguage="en",iiextmetadatafilter="Artist|Attribution|Credit|Restrictions|ImageDescription|ObjectName|LicenseShortName|LicenseUrl|Copyrighted") if files else {}
    for m in members:
        client.check()
        mid=m["id"];cand,reason=decisions[mid]
        if not cand:
            manifest.pop(mid,None)
            record(state,m,day,reason,fallback_details.get(mid),retry=14)
            continue
        pages=find_pages(commons,[cand["source_file"]])
        info=pages[0].get("imageinfo",[None])[0] if pages and pages[0].get("imageinfo") else None
        if not info:
            manifest.pop(mid,None);record(state,m,day,"commons_file_not_found",cand);continue
        canonical=pages[0]["title"]
        cand["source_file"]=canonical
        # A primary P18 may be unsuitable even if the person is verified.
        # For unresolved members try the other subject-verified routes, while
        # retaining the primary refusal if no eligible alternate is found.
        _,primary_reason=eligible_license(info)
        if mid not in manifest and (primary_reason or info.get("mime") not in {"image/jpeg","image/png","image/webp"} or GROUP.search(canonical)) and not cand.get("candidate_method"):
            qid=cand["wikidata_id"]
            alternate,stats=discover_candidate(client,m,page_map[mid],qid,entities.get(qid,{}),exclude_files=(canonical,))
            fallback_details[mid]={"wikidata_id":qid,"candidate_search":stats}
            if alternate:
                result=client.api(WC,action="query",titles=alternate["source_file"],redirects=1,
                    prop="imageinfo",iiprop="url|size|mime|sha1|timestamp|extmetadata",iiurlwidth=330,
                    iiextmetadatalanguage="en",iiextmetadatafilter=COMMONS_METADATA)
                ap=find_pages(result,[alternate["source_file"]])
                if ap and ap[0].get("imageinfo"):
                    cand=alternate;canonical=ap[0]["title"];cand["source_file"]=canonical;info=ap[0]["imageinfo"][0]
                    decisions[mid]=(cand,None)
        other_qids={c["wikidata_id"] for other,(c,_) in decisions.items() if other!=mid and c and file_key(c["source_file"])==file_key(canonical)}
        # Conflicts from earlier runs are retained in the operational ledger.
        other_qids.update(x.get("wikidata_id") for other,x in state.items() if other!=mid and file_key(x.get("source_file"))==file_key(canonical))
        if any(q and q!=cand["wikidata_id"] for q in other_qids):
            manifest.pop(mid,None);record(state,m,day,"shared_multi_person_image",cand,retry=30)
            for other,p in ([] if preserve_existing else list(manifest.items())):
                if p.get("wikidata_id")!=cand["wikidata_id"] and file_key(p.get("source_file"))==file_key(canonical):
                    manifest.pop(other,None)
                    if other in state:state[other].update(status="shared_multi_person_image",retry_after=(day+dt.timedelta(days=30)).isoformat())
            continue
        lic,reason=eligible_license(info)
        if reason or info.get("mime") not in {"image/jpeg","image/png","image/webp"} or GROUP.search(canonical):
            detail={**fallback_details.get(mid,{}),**cand}
            if reason=="personality_rights_review":detail["restriction_notice"]=meta_value(info,"Restrictions")
            manifest.pop(mid,None);record(state,m,day,reason or "image_not_individual_raster",detail,retry=30);continue
        # Do not show one source photo as two distinct politicians. A person who
        # moves between houses can retain the same verified Wikidata QID.
        collisions=[other for other,p in manifest.items() if other!=mid and p.get("wikidata_id")!=cand["wikidata_id"] and file_key(p["source_file"])==file_key(canonical)]
        if collisions:
            manifest.pop(mid,None);record(state,m,day,"shared_multi_person_image",cand,retry=30)
            for other in ([] if preserve_existing else collisions):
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
            for other in ([] if preserve_existing else collisions):
                manifest.pop(other,None)
                if other in state:state[other].update(status="shared_multi_person_image",retry_after=(day+dt.timedelta(days=30)).isoformat())
            continue
        source_url="https://commons.wikimedia.org/wiki/"+urllib.parse.quote(canonical.replace(" ","_"),safe=":/()")
        manifest[mid]={"member_id":mid,"identity":identity(m),**cand,**lic,
                       "source_url":source_url,"source_sha1":sha,"local_path":path,
                       "modifications":"縮小・WebP変換（トリミングなし）","review_status":"auto_verified",
                       "checked_at":day.isoformat()}
        record(state,m,day,"ready",{**fallback_details.get(mid,{}),**cand},retry=90)


def validate(folder,manifest=None):
    if manifest is None:manifest=read(folder/"manifest.json",{"photos":{}})["photos"]
    for mid,p in manifest.items():
        if not MEMBER_ID.fullmatch(mid) or p["member_id"]!=mid or p["review_status"]!="auto_verified":
            raise ValueError(f"Invalid portrait identity: {mid}")
        path=p["local_path"]
        if not IMAGE_FILE.fullmatch(path) or not (folder/path).is_file():raise ValueError(f"Missing image: {mid}")
        if p.get("source_kind")==official.PROVIDER:
            if not official.verify_metadata(p):raise ValueError(f"Unverified official portrait metadata: {mid}")
        elif not QID.fullmatch(p.get("wikidata_id","")) or not p["source_url"].startswith("https://commons.wikimedia.org/wiki/File:") or not p["license_url"].startswith("https://creativecommons.org/") or not p["author"] or p.get("restrictions"):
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


def refresh(data,folder,state_path,limit,budget,only_no_candidate=False,only_unresolved=False):
    members=load_members(data);day=today_jst()
    manifest=read(folder/"manifest.json",{"photos":{}})["photos"]
    state=read(state_path,{"members":{}})["members"]
    # A matching hash/name alone is not enough if the official reading changes.
    targeted=only_no_candidate or only_unresolved
    for m in members:
        if targeted:continue
        old=manifest.get(m["id"])
        if old and old.get("identity")!=identity(m):
            manifest.pop(m["id"]);state.pop(m["id"],None)
        if old and not (folder/old.get("local_path","")).is_file():
            manifest.pop(m["id"],None);state.pop(m["id"],None)
        if m["id"] not in manifest and state.get(m["id"],{}).get("status")=="ready":
            state.pop(m["id"],None)
    due=[m for m in members if manifest.get(m["id"],{}).get("source_kind")!=official.PROVIDER and status_due(state.get(m["id"],{}),m,day)]
    if only_no_candidate:
        due=[m for m in due if m["id"] not in manifest and state.get(m["id"],{}).get("status")=="no_unique_person_image"]
    elif only_unresolved:
        due=[m for m in due if m["id"] not in manifest]
    if targeted:
        print(f"Targeted portrait discovery: {len(due)} unresolved records; preserving {len(manifest)} cached portraits",flush=True)
    # Unchecked first; then longest-outstanding retry; keep old sessions' photos.
    due.sort(key=lambda m:(state.get(m["id"],{}).get("checked_at",""),
        RETRY_PRIORITY.get(state.get(m["id"],{}).get("status"),-1) if targeted else 0,m["id"]))
    due=due[:limit]
    client=Client(budget)
    done=0
    try:
        # Wikipedia titles are independently chunked to stay under API limits.
        batch_size=4 if targeted else 12
        for start in range(0,len(due),batch_size):
            batch=due[start:start+batch_size]
            collect_batch(client,batch,manifest,state,folder,day,preserve_existing=targeted)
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
    p.add_argument("--official-only",action="store_true",help="Collect only verified Kantei official profiles")
    p.add_argument("--only-no-candidate",action="store_true",help="Retry only unresolved photo-candidate records; preserve existing portraits")
    p.add_argument("--only-unresolved",action="store_true",help="Retry due unresolved portraits, preserving all existing assets")
    a=p.parse_args()
    if a.validate_only:validate(a.photo_dir)
    elif a.official_only:official.collect(sys.modules[__name__],a.data_dir,a.photo_dir,a.state_file,ROOT/"scripts/official_photo_sources.json",max(5,a.budget_seconds))
    else:refresh(a.data_dir,a.photo_dir,a.state_file,max(0,a.limit),max(5,a.budget_seconds),only_no_candidate=a.only_no_candidate,only_unresolved=a.only_unresolved)


if __name__=="__main__":main()
