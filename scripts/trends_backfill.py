#!/usr/bin/env python3
"""Plan a serial year matrix and audit complete aggregate artifacts."""
from __future__ import annotations
import argparse
import datetime as dt
import json
import os
import re
from pathlib import Path
from zoneinfo import ZoneInfo

PREFIX="diet-trends-normalized-v3-"

def plan(selection,as_of):
    years=set()
    for item in selection.split(","):
        match=re.fullmatch(r"(\d{4})(?:-(\d{4}))?",item.strip())
        if not match:
            raise ValueError("Expected years or inclusive year ranges")
        first=int(match[1]);last=int(match[2] or match[1])
        if not 1947<=first<=last<=as_of.year:
            raise ValueError("Year outside 1947 to current year")
        years.update(range(first,last+1))
    if not years or len(years)>256:
        raise ValueError("Invalid matrix size")
    return {"include":[{"year":year,"block":1+(year-1947)//16,
                        "until":min(dt.date(year,12,31),as_of).isoformat()}
                       for year in sorted(years)]}

def audit(matrix,names):
    present=set(names)
    missing=[x for x in matrix["include"] if PREFIX+str(x["year"]) not in present]
    return {"include":missing}

def output(key,value):
    with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as fh:
        print(f"{key}={value}",file=fh)

def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="mode",required=True)
    sub.add_parser("plan")
    a=sub.add_parser("audit");a.add_argument("--names",type=Path,required=True)
    a.add_argument("--final",action="store_true")
    args=p.parse_args()
    if args.mode=="plan":
        matrix=plan(os.environ["REQUESTED_YEARS"],dt.datetime.now(ZoneInfo("Asia/Tokyo")).date())
        output("matrix",json.dumps(matrix,separators=(",",":")))
        output("count",len(matrix["include"]))
    else:
        matrix=json.loads(os.environ["PLANNED_MATRIX"])
        missing=audit(matrix,args.names.read_text(encoding="utf-8").splitlines())
        n=len(missing["include"]);total=len(matrix["include"])
        output("matrix",json.dumps(missing,separators=(",",":")));output("count",n)
        heading="Final coverage" if args.final else "First pass coverage"
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as fh:
            print(f"## {heading}\n\nCompleted: **{total-n}/{total} years**",file=fh)
            if n:
                print("\nMissing years: "+", ".join(str(x["year"]) for x in missing["include"]),file=fh)
        if args.final and n:
            raise SystemExit(f"{n} years still missing after retry")

if __name__=="__main__":
    main()
