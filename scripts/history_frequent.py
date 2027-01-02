"""Mount the verified V6 annual frequency supplement without changing other ranks."""
from __future__ import annotations
import gzip
import hashlib
import json
from pathlib import Path
from collections import Counter

RUN=52944594964
LIMIT=200

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def write(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,separators=(",",":")),encoding="utf-8")

def require(ok,msg):
    if not ok:
        raise ValueError(msg)

def apply_year(target, annual, supplement, excluded, get_series):
    """Validate every frequency entry against the existing full series and
    preserve the established evidence for any term already in a ranking."""
    year=annual["year"]
    require(target["year"]==year and "frequent" not in target,f"{year}: incompatible annual data")
    for field in ("tokens","speech_records","word_count"):
        require(supplement[field]==annual[field],f"{year}: {field} mismatch")
    rows=supplement["rows"]
    require(len(rows)==LIMIT and LIMIT<=supplement["candidate_count"]<=annual["word_count"],f"{year}: frequency count")
    require(rows==sorted(rows,key=lambda r:(-r[2],r[0])),f"{year}: invalid order")
    require(len({r[0] for r in rows})==LIMIT and len({r[1] for r in rows})==LIMIT,f"{year}: duplicate frequency entries")
    ranked=[];added_words=added_links=0
    for word_id,word,count,meeting_count,observed,refs in rows:
        require(word not in excluded and count>=annual["terms_min_count"] and 0<=word_id<annual["word_count"],f"{year}: excluded or invalid {word}")
        series=get_series(word)
        require(series.get(year)==count and len(series)==observed,f"{year}: incorrect count {word}")
        require(0<=meeting_count<=annual["meetings"],f"{year}: invalid meeting count {word}")
        require(isinstance(refs,list) and all(r["url"].startswith("https://kokkai.ndl.go.jp/") and 0<r["count"]<=count for r in refs),f"{year}: invalid sources for {word}")
        k=str(word_id)
        if k in target["evidence"]:
            require(target["evidence"][k]==refs,f"{year}: previous sources differ for {word}")
        elif refs:
            target["evidence"][k]=refs;added_words+=1;added_links+=len(refs)
        ranked.append({"word":word,"word_id":word_id,"count":count,"meeting_count":meeting_count,
                       "per_10000":round(count*10000/annual["tokens"],6),"observed_years":observed})
    target["frequent"]=ranked
    target["candidate_counts"]["frequent"]=supplement["candidate_count"]
    return added_words,added_links

def mount(data:Path, bundles:Path):
    index=read(data/"index.json")
    require(index["source_run"]==RUN and index["analysis_revision"]==6,f"Incompatible V6 snapshot: {data}")
    years={}
    for path in sorted(bundles.glob("*.json.gz")):
        payload=json.loads(gzip.decompress(path.read_bytes()))
        require(payload["source_run"]==RUN and payload["limit"]==LIMIT,f"Invalid bundle {path}")
        for y,row in payload["years"].items():
            require(y not in years,f"Duplicate supplement year {y}")
            years[y]=row
    expected={str(y) for y in range(1947,2027)}
    require(set(years)==expected and {str(a["year"]) for a in index["annual"]}==expected,"Frequency supplement must cover all 80 years")
    excluded=set(index["ranking_excluded_labels"])
    cache={}
    def get_series(word):
        key=hashlib.sha256(word.encode()).hexdigest()[:2]
        if key not in cache:
            cache[key]={w:dict(pairs) for w,pairs in read(data/"series"/f"{key}.json")}
        return cache[key].get(word,{})
    added_words=added_links=0
    for annual in index["annual"]:
        year=annual["year"];path=data/"years"/f"{year}.json"
        target=read(path)
        n,l=apply_year(target,annual,years[str(year)],excluded,get_series)
        added_words+=n;added_links+=l
        write(path,target)
    index["method"]["frequent"]="descending occurrence count among retained rankable words; >=20 occurrences annual cutoff; top 200; equal counts ordered by original V6 word ID"
    index["method"]["frequent_limit"]=LIMIT
    index["frequency_extension"]={"source_run":RUN,"years":80,"rows":80*LIMIT}
    write(data/"index.json",index)
    audit_path=data/"audit.json";audit=read(audit_path)
    audit["frequency_extension"]={"source_run":RUN,"years":80,"rank_rows_added":80*LIMIT,
        "evidence_words_added":added_words,"evidence_links_added":added_links,
        "original_rank_rows":audit["rank_rows"],"original_evidence_words":audit["evidence_words"],"original_evidence_links":audit["evidence_links"]}
    audit["rank_rows"]+=80*LIMIT;audit["evidence_words"]+=added_words;audit["evidence_links"]+=added_links
    write(audit_path,audit)
    print(f"Mounted V6 frequency: 80 years, {80*LIMIT} rows; {added_links} additional original-source links")
