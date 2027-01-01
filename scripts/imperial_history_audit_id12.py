#!/usr/bin/env python3
"""Audit Imperial Diet ID-0.12.0 cross-year results and export evidence-linked static data."""
import argparse
import hashlib
import json
import math
import re
import shutil
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from imperial_history_id12 import YEARS, PREFIX, REVISION, RUN_ID, load_year, rate, read, write, check, comparison

KINDS=("distinctive","rising_yoy","rising_5y","newly_retained","concentrated","frequent")
SAMPLE_YEARS=(1890,1905,1915,1925,1927,1933,1942,1945,1947)
SID=re.compile(r"^[A-Za-z0-9]+_[0-9]+$")


def shard_id(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:2]


def source_rows(folder, manifest, word_id, cache):
    shard=word_id//manifest["word_shard"]
    if shard not in cache:
        cache[shard]=read(folder/"words"/f"{shard:04d}.json")
    part=cache[shard]
    detail=part["rows"][word_id%manifest["word_shard"]]
    refs=detail[manifest["word_detail_fields"].index("sources")]
    result=[]
    for sid_index,count in refs:
        sid,date,speaker,override=part["sources"][sid_index]
        check(bool(SID.fullmatch(sid)), "Invalid source identifier")
        issue,order=sid.rsplit("_",1)
        url=override or "https://teikokugikai-i.ndl.go.jp/txt/"+issue+"/"+str(int(order))
        u=urlsplit(url)
        check(u.scheme=="https" and u.hostname=="teikokugikai-i.ndl.go.jp" and not u.username and not u.password,
              "Untrusted source URL")
        check(type(count) is int and count>0 and isinstance(date,str), "Bad source reference")
        result.append({"date":date,"speaker":speaker or "", "count":count,"url":url})
    return result


def audit_and_export(history, source, out):
    index=read(history/"index.json")
    check(index["schema"]==1 and index["analysis_revision"]==REVISION and index["source_run"]==RUN_ID,
          "Unexpected history version or provenance")
    check([r["year"] for r in index["annual"]]==list(YEARS),"Expected 58 annual rows")
    year_info={r["year"]:r for r in index["annual"]}
    annual={y:load_year(source,y) for y in YEARS}
    for y in YEARS:
        for k in ("period","tokens","meetings","speech_records","word_count","source_snapshot"):
            check(year_info[y][k]==annual[y][k],f"{y}: annual metadata mismatch {k}")
    words={}
    catalog=defaultdict(list)
    row_count=0
    for filename in sorted((history/"series").glob("*.json")):
        for word,pairs in read(filename):
            check(shard_id(word)==filename.stem and word not in words,"Incorrect or duplicate word shard")
            obs=dict(pairs)
            check(len(obs)==len(pairs)>0 and list(obs)==sorted(obs),"Duplicate/unordered observation")
            for y,count in obs.items():
                check(y in annual and word in annual[y]["words"] and annual[y]["words"][word][0]==count,
                      f"{word}/{y}: series row mismatch")
            row_count+=len(pairs)
            words[word]=obs
            catalog[shard_id(word[0])].append(word)
    check(row_count==index["total_word_year_rows"]==sum(r["word_count"] for r in index["annual"]),
          "Incomplete series coverage")
    check(len(words)==index["unique_retained_words"],"Incorrect vocabulary size")
    check(index["total_speech_records"]==sum(r["speech_records"] for r in index["annual"]),
          "Incorrect speech total")
    data=out/"data"
    data.mkdir(parents=True,exist_ok=False)
    shutil.copytree(history/"series",data/"series")
    for key,items in catalog.items():
        write(data/"catalog"/(key+".json"),sorted(items))
    excluded=set(index["ranking_excluded_labels"])
    report={"years":len(YEARS),"series_rows":row_count,"retained_words":len(words),
            "speech_records":index["total_speech_records"],"rank_rows":0,"evidence_words":0,"evidence_links":0,
            "samples":{}}
    for y in YEARS:
        rank=read(history/"years"/f"{y}.json")
        check(rank["year"]==y,f"{y}: wrong ranking year")
        dest=source/f"{PREFIX}{y}"/"public"
        manifest=read(dest/"index.json")
        found={}; cache={}; tokens=annual[y]["tokens"]
        for kind in KINDS:
            rows=rank[kind]
            check(len(rows)<=100 and len(rows)==min(100,rank["candidate_counts"][kind]), "Ranking limit")
            check(len({r["word"] for r in rows})==len(rows),"Duplicate ranking word")
            key_func=(lambda r:(-r["score"],-r["count"],r["word"])) if kind in KINDS[:3] else (lambda r:(-r["count"],r["word"])) if kind=="frequent" else (lambda r:(-r["per_10000"],-r["count"],r["word"]))
            check(rows==sorted(rows,key=key_func),"Unsorted ranking")
            for r in rows:
                w=r["word"]; obs=words[w]
                expected=annual[y]["words"][w]
                check(w not in excluded and expected==(r["count"],r["meeting_count"],r["word_id"]),"Invalid ranked item")
                check(r["count"]>=(20 if kind=="frequent" else 50) and r["meeting_count"]>=(1 if kind=="frequent" else 3) and r["observed_years"]==len(obs),"Ranking eligibility")
                check(math.isclose(r["per_10000"],rate(r["count"],tokens),abs_tol=0.00000051),"Rate mismatch")
                if kind in KINDS[:3]:
                    prev=(sorted(k for k in obs if k!=y) if kind=="distinctive" else
                          [y-1] if kind=="rising_yoy" else list(range(y-5,y)))
                    check(prev==r["reference_years"] and all(k in obs for k in prev),"Incorrect reference years")
                    if kind=="distinctive":check(len(prev)>=3,"Low reference coverage")
                    comp=comparison(r["count"],tokens,sum(obs[k] for k in prev),
                                    sum(annual[k]["tokens"] for k in prev),prev)
                    check(all(r[k]==v for k,v in comp.items()) and r["lift"]>=1.5,"Incorrect reference metric")
                elif kind=="newly_retained":
                    check(y-1 in annual and y-1 not in obs and r["previous_count"] is None and r["first_retained_year"]==min(obs),"Invalid retained candidate")
                elif kind=="concentrated":
                    check(len(obs)<=3 and math.isclose(r["observed_count_share"],obs[y]/sum(obs.values()),abs_tol=0.00000051),"Invalid concentration")
                wid=str(r["word_id"])
                if wid not in found:
                    found[wid]=source_rows(dest,manifest,r["word_id"],cache)
                    check(0<len(found[wid])<=3 and all(s["date"].startswith(str(y)) for s in found[wid]),"Evidence absent or wrong year")
                report["rank_rows"]+=1
        report["evidence_words"]+=len(found)
        report["evidence_links"]+=sum(map(len,found.values()))
        rank["evidence"]=found
        # Confirm the independently verified frequency top 50 exactly.
        check([(r["word"],r["count"]) for r in rank["frequent"][:50]]==[(r[1],r[2]) for r in manifest["top_frequent"][:50]],f"{y}: frequent mismatch")
        write(data/"years"/f"{y}.json",rank)
        if y in SAMPLE_YEARS:
            report["samples"][str(y)]={kind:[r["word"] for r in rank[kind][:8]] for kind in KINDS}
    index["catalog_shards"]=sorted(catalog)
    index["preview_evidence"]="Top ranked word-year rows only; exact historical source IDs from ID-0.12.0."
    write(data/"index.json",index)
    write(data/"audit.json",report)
    print("HISTORY_AUDIT "+json.dumps({k:v for k,v in report.items() if k!="samples"},ensure_ascii=False))
    for year,sample in report["samples"].items():
        print("HISTORY_SAMPLE "+year+" "+json.dumps(sample,ensure_ascii=False))
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--history",type=Path,required=True);p.add_argument("--source",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args();audit_and_export(args.history,args.source,args.output)
