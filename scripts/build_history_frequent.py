#!/usr/bin/env python3
"""Extract exact annual frequency rankings from the saved V6 normalization outputs.

The original preview omitted the frequency metric. Do not derive it from the
five truncated ranking tables: the annual word index and source shards are
authoritative. Verify the same snapshot pins, the 50 original leaders, and the
published full word series before saving the small, immutable supplement.
"""
from __future__ import annotations
import argparse
import gzip
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

RUN=52944594964
LIMIT=200

def read(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))

def require(cond, message):
    if not cond:
        raise ValueError(message)

def url_for(speech_id, override):
    if override:
        require(override.startswith("https://kokkai.ndl.go.jp/"), f"Unexpected source URL {override}")
        return override
    match=re.fullmatch(r"([0-9A-Za-z]+)_([0-9]+)",speech_id)
    require(match is not None, f"Unrecognized speech ID {speech_id}")
    return f"https://kokkai.ndl.go.jp/txt/{match[1]}/{int(match[2])}"

def evidence(shard, row, fields, source_fields):
    result=[]
    for source_id,count in row[fields.index("sources")]:
        source=dict(zip(source_fields,shard["sources"][source_id]))
        result.append({"date":source["date"],"speaker":source["speaker"],"count":count,
                       "url":url_for(source["speechID"],source.get("url_override"))})
    return result

def build(artifacts:Path, snapshot:Path, output:Path):
    idx=read(snapshot/"index.json")
    require(idx["source_run"]==RUN and idx["analysis_revision"]==6,"Wrong historical snapshot")
    excluded=set(idx["ranking_excluded_labels"])
    series={}
    for key in idx["series_shards"]:
        for word,pairs in read(snapshot/"series"/f"{key}.json"):
            require(word not in series,"Duplicate series "+word)
            series[word]=dict(pairs)
    require(len(series)==idx["unique_retained_words"],"Series count mismatch")
    decades=defaultdict(dict)
    for annual in idx["annual"]:
        year=annual["year"]
        public=artifacts/f"diet-trends-normalized-v6-{year}"/"public"
        x=read(public/"index.json")
        for key in ("analysis_revision","period","tokens","speech_records","meetings","word_count","source_snapshot"):
            want=idx["analysis_revision"] if key=="analysis_revision" else annual[key]
            require(x[key]==want,f"{year}: {key} mismatch")
        require(set(x["ranking_excluded_labels"])==excluded,f"{year}: exclusions mismatch")
        words=read(public/"words"/"index.json")
        require(len(words)==annual["word_count"],f"{year}: word count mismatch")
        fields=x["word_index_fields"]
        ranked=[]
        for word_id, row in enumerate(words):
            r=dict(zip(fields,row))
            word,count=r["word"],r["count"]
            require(series.get(word,{}).get(year)==count,f"{year}: series mismatch {word}")
            if word not in excluded:
                ranked.append((word_id,word,count,r["meeting_count"],len(series[word])))
        ranked.sort(key=lambda row:(-row[2],row[0]))
        original=x["top_frequent"]
        # Independently confirm the frequency leaders that V6 itself exported;
        # ties at the cutoff may have a different stable presentation order.
        require(len(original)==50,f"{year}: missing original leaders")
        require([x[2] for x in original]==[r[2] for r in ranked[:50]],f"{year}: top 50 count mismatch")
        candidates={r[0]:r for r in ranked}
        for word_id,word,count,_,__,meetings in original:
            require(candidates[word_id][1:4]==(word,count,meetings),f"{year}: original leader mismatch")
        preview=read(snapshot/"years"/f"{year}.json")
        shards={}
        top=[]
        for word_id,word,count,meetings,observed in ranked[:LIMIT]:
            shard_id=word_id//x["word_shard"]
            if shard_id not in shards:
                shards[shard_id]=read(public/"words"/f"{shard_id:04d}.json")
            shard=shards[shard_id]
            row=shard["rows"][word_id%x["word_shard"]]
            refs=evidence(shard,row,x["word_detail_fields"],x["source_fields"])
            if str(word_id) in preview["evidence"]:
                require(preview["evidence"][str(word_id)]==refs,f"{year}: existing evidence mismatch {word}")
            top.append([word_id,word,count,meetings,observed,refs])
        require(len(top)==LIMIT,f"{year}: insufficient frequency entries")
        decades[year//10*10][str(year)]={"tokens":annual["tokens"],"word_count":annual["word_count"],
            "speech_records":annual["speech_records"],"candidate_count":len(ranked),"rows":top}
        print(f"{year}: {len(top)} leaders / {len(ranked)} rankable; {top[0][1]} {top[0][2]}回",flush=True)
    require(sum(len(x) for x in decades.values())==80,"Expected 80 years")
    output.mkdir(parents=True,exist_ok=True)
    for decade,years in sorted(decades.items()):
        data=json.dumps({"source_run":RUN,"limit":LIMIT,"years":years},ensure_ascii=False,separators=(",",":")).encode()
        (output/f"{decade}.json.gz").write_bytes(gzip.compress(data,compresslevel=9,mtime=0))
    print(f"Verified 80 years, {LIMIT*80} rows, {len(decades)} bundles",flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--artifacts",type=Path,required=True)
    p.add_argument("--snapshot",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();build(a.artifacts,a.snapshot,a.output)
