#!/usr/bin/env python3
"""Reanalyze the complete v3 archival run without requesting NDL again."""
from __future__ import annotations
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import tempfile

from trends_backfill import plan as plan_years, output
from trends_core import month_ranges
from trends_archive import month_path
from trends_normalize import ANALYSIS_REVISION

SOURCE_RUN = 52753397773
SOURCE_AS_OF = dt.date(2026,12,30)
SOURCE_PREFIX = "diet-trends-normalized-v3-"
RESULT_PREFIX = "diet-trends-normalized-v5-"
RAW_PATTERN = re.compile(r"diet-trends-raw-v1-(\d{4})-\d+-(?:first|retry)$")
COUNTS = ("meetings","speech_records","analyzed_speeches","baseline_tokens")
IDENTITY_COUNTS = ("members","caucuses","meeting_types","member_tokens","caucus_tokens")


def make_plan(selection,artifacts):
    if ANALYSIS_REVISION != 5:
        raise ValueError("Expected revision 5 code")
    by_name={};raw_by_year={}
    for a in artifacts:
        if a.get("expired"):continue
        name=a["name"];aid=a["id"]
        if not isinstance(aid,int) or aid<=0:raise ValueError("Invalid artifact ID")
        if name in by_name:raise ValueError("Duplicate source artifact name")
        by_name[name]=aid
        match=RAW_PATTERN.fullmatch(name)
        if match:raw_by_year.setdefault(int(match[1]),[]).append(name)
    matrix=plan_years(selection,SOURCE_AS_OF)
    for row in matrix["include"]:
        year=row["year"]
        raws=raw_by_year.get(year,[])
        baseline_name=SOURCE_PREFIX+str(year)
        if len(raws)!=1 or baseline_name not in by_name:
            raise ValueError(f"Expected exactly one raw snapshot and one baseline for {year}")
        row.update(raw_name=raws[0],raw_id=by_name[raws[0]],
                   baseline_name=baseline_name,baseline_id=by_name[baseline_name])
    return matrix


def audit(matrix,names):
    present=set(names)
    return {"include":[row for row in matrix["include"]
                        if RESULT_PREFIX+str(row["year"]) not in present]}


def expected_period(year):
    first=dt.date(year,1,1)
    if not 1947<=year<=SOURCE_AS_OF.year:raise ValueError("Unsupported source year")
    last=min(dt.date(year,12,31),SOURCE_AS_OF)
    return {"from":first.isoformat(),"until":last.isoformat()}


def validate_baseline(baseline,year):
    if baseline.get("normalization",{}).get("version")!=3:
        raise ValueError("Wrong source analysis revision")
    if baseline.get("source_mode")!="archive":
        raise ValueError("Source baseline is not archival")
    if baseline.get("period")!=expected_period(year):
        raise ValueError("Source period mismatch")
    if any(type(baseline.get(k)) is not int or baseline[k]<=0 for k in COUNTS):
        raise ValueError("Invalid source coverage counts")
    if any(type(baseline.get(k)) is not int or baseline[k]<0 for k in IDENTITY_COUNTS):
        raise ValueError("Invalid source identity coverage")


def validate_result(result,baseline,snapshot):
    if result.get("normalization",{}).get("version")!=5:
        raise ValueError("Wrong result revision")
    if result.get("source_mode")!="archive" or result.get("api_requests")!=0:
        raise ValueError("Non-archival requests detected")
    if result.get("period")!=baseline["period"] or result.get("source_snapshot")!=snapshot:
        raise ValueError("Result provenance mismatch")
    for key in COUNTS+IDENTITY_COUNTS:
        if result.get(key)!=baseline[key]:
            raise ValueError(f"Coverage mismatch {key}: {result.get(key)} != {baseline[key]}")


def reanalyze(year,raw,baseline_path,out,raw_id,baseline_id):
    from benchmark_trends_metrics import run
    if ANALYSIS_REVISION!=5:raise ValueError("Not revision 5")
    baseline=json.loads(Path(baseline_path).read_text(encoding="utf-8"))
    validate_baseline(baseline,year)
    first=dt.date.fromisoformat(baseline["period"]["from"])
    last=dt.date.fromisoformat(baseline["period"]["until"])
    raw=Path(raw);out=Path(out)
    expected={month_path(raw,a).name for a,_ in month_ranges(first,last)}
    present={p.name for p in raw.glob("*.json.gz")}
    if present!=expected:
        raise ValueError(f"Source month mismatch: missing={sorted(expected-present)}, extra={sorted(present-expected)}")
    if raw_id<=0 or baseline_id<=0:raise ValueError("Invalid source artifact IDs")
    snapshot={"run_id":SOURCE_RUN,"raw_artifact_id":raw_id,"baseline_artifact_id":baseline_id,
              "baseline_revision":3}
    if out.exists():raise ValueError("Refusing to overwrite existing output")
    # run() uses load_month() exclusively here, validating every date window
    # and ID. Archive mode never constructs an NDL client.
    with tempfile.TemporaryDirectory(prefix="agon-v5-offline-") as d:
        run(first,last,Path(d),out,raw_archive=raw,source_snapshot=snapshot)
    result=json.loads((out/"summary.json").read_text(encoding="utf-8"))
    validate_result(result,baseline,snapshot)
    manifest=json.loads((out/"public/index.json").read_text(encoding="utf-8"))
    if (manifest.get("analysis_revision")!=5 or manifest.get("source_snapshot")!=snapshot
        or manifest.get("period")!=baseline["period"]
        or manifest.get("tokens")!=baseline["baseline_tokens"]
        or manifest.get("meetings")!=baseline["meetings"]
        or manifest.get("speech_records")!=baseline["speech_records"]
        or manifest.get("entity_count")!={"members":baseline["members"],"caucuses":baseline["caucuses"],
                                         "committees":baseline["meeting_types"]}):
        raise ValueError("Public manifest coverage mismatch")
    print("ARCHIVE_VERIFIED "+json.dumps({"year":year,"api_requests":0,**{k:result[k] for k in COUNTS+IDENTITY_COUNTS}}))


def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="mode",required=True)
    q=sub.add_parser("plan");q.add_argument("--artifacts",required=True,type=Path)
    q=sub.add_parser("year");q.add_argument("--year",required=True,type=int)
    q.add_argument("--raw",required=True,type=Path);q.add_argument("--baseline",required=True,type=Path)
    q.add_argument("--output",required=True,type=Path);q.add_argument("--raw-id",required=True,type=int)
    q.add_argument("--baseline-id",required=True,type=int)
    q=sub.add_parser("audit");q.add_argument("--names",required=True,type=Path);q.add_argument("--final",action="store_true")
    args=p.parse_args()
    if args.mode=="plan":
        artifacts=[json.loads(line) for line in args.artifacts.read_text(encoding="utf-8").splitlines() if line.strip()]
        matrix=make_plan(os.environ["REQUESTED_YEARS"],artifacts)
        output("matrix",json.dumps(matrix,separators=(",",":")));output("count",len(matrix["include"]))
    elif args.mode=="year":
        reanalyze(args.year,args.raw,args.baseline,args.output,args.raw_id,args.baseline_id)
    else:
        matrix=json.loads(os.environ["PLANNED_MATRIX"])
        missing=audit(matrix,args.names.read_text(encoding="utf-8").splitlines())
        remaining=len(missing["include"]);total=len(matrix["include"])
        output("matrix",json.dumps(missing,separators=(",",":")));output("count",remaining)
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:
            print(f"## {'Final' if args.final else 'First pass'} archive-only v5 coverage\n\nCompleted: **{total-remaining}/{total} years**",file=f)
            print(f"\nSource run: {SOURCE_RUN}; NDL requests: 0 in verified years.",file=f)
            if remaining:print("\nMissing: "+", ".join(str(row["year"]) for row in missing["include"]),file=f)
        if args.final and remaining:raise SystemExit(f"{remaining} missing years after retry")

if __name__=="__main__":
    main()
