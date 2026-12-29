#!/usr/bin/env python3
"""Reproducible full-year research run; upload aggregates only."""
import argparse
import datetime as dt
import json
import tempfile
import time
from collections import Counter,defaultdict
from pathlib import Path

from trends_core import NDLClient,archive_bytes,compact,iter_meetings,month_ranges,write_atomic
from trends_metrics import (MetricsTerms,MIN_TERM_COUNT,prepare_meeting,observed_reading,
                            prune_nested,collect_metrics,summary)


def run(start,end,work,output):
    begun=time.monotonic();client=NDLClient();tokenizer=MetricsTerms()
    counts=Counter();readings=defaultdict(set);paths=[];seen=set();speeches=0
    analyzed=0;tokens=0;analyze_seconds=0;cache_bytes=0
    for first,last in month_ranges(start,end):
        month_count=0;month_tokens=0
        for m in iter_meetings(client,first,last):
            issue=m["issueID"]
            if issue in seen:raise ValueError("Duplicate meeting across partitions")
            seen.add(issue);month_count+=1;speeches+=len(m.get("speechRecord") or [])
            t=time.monotonic();r=prepare_meeting(m,tokenizer);analyze_seconds+=time.monotonic()-t
            path=work/(issue+".json.gz")
            _,data=archive_bytes(r);write_atomic(path,data);paths.append(path);cache_bytes+=len(data)
            for s in r["speeches"]:
                analyzed+=1;tokens+=s["tokens"];month_tokens+=s["tokens"]
                observed_reading(s,readings);counts.update(s["terms"])
        print("MONTH_METRICS "+json.dumps({"month":first.strftime("%Y-%m"),"meetings":month_count,"tokens":month_tokens},ensure_ascii=False),flush=True)
    if tokens!=sum(tokenizer.base.values()):raise ValueError("Baseline total divergence")
    p=prune_nested(counts,tokenizer.nested,tokenizer.base)
    chosen={w for w,n in counts.items() if n>=MIN_TERM_COUNT and w not in p}
    t=time.monotonic();result=collect_metrics(paths,chosen,readings,[first.strftime("%Y-%m") for first,_ in month_ranges(start,end)]);aggregate_seconds=time.monotonic()-t
    if result["tokens"]!=tokens or any(result["words"][w]["count"]!=counts[w] for w in chosen):
        raise ValueError("Aggregate total divergence")
    report=summary(result,chosen,p,counts,tokenizer.base)
    report.update({"period":{"from":start.isoformat(),"until":end.isoformat()},"meetings":len(seen),
                   "speech_records":speeches,"analyzed_speeches":analyzed,"internal_cache_gzip_bytes":cache_bytes,
                   "api_requests":client.requests,"tokenize_seconds":round(analyze_seconds,3),
                   "aggregate_seconds":round(aggregate_seconds,3),"elapsed_seconds":round(time.monotonic()-begun,3)})
    output.mkdir(parents=True,exist_ok=True)
    detail={"version":1,"period":report["period"],"method":report["method"],**result}
    write_atomic(output/"metrics.json",compact(detail)+b"\n")
    report["metrics_json_bytes"]=(output/"metrics.json").stat().st_size
    write_atomic(output/"summary.json",compact(report)+b"\n")
    print("METRICS_RESULT "+json.dumps(report,ensure_ascii=False),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument("--from-date",default="2025-01-01");p.add_argument("--until-date",default="2025-12-31")
    p.add_argument("--output",type=Path,required=True);args=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="agon-metrics-") as d:
        run(dt.date.fromisoformat(args.from_date),dt.date.fromisoformat(args.until_date),Path(d),args.output)
if __name__=="__main__":main()
