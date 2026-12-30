#!/usr/bin/env python3
"""Checkpoint NDL source snapshots by complete calendar month.

Raw meeting records are separate from the public aggregate tree. Only a
validated, completed date partition can be reused; no failed month is zero.
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
from pathlib import Path

from trends_core import ISSUE_ID, NDLClient, archive_bytes, iter_meetings, month_ranges, write_atomic

FORMAT = 1


def month_path(root, first):
    return Path(root) / (first.strftime("%Y-%m") + ".json.gz")


def validate(value, first, last):
    if not isinstance(value,dict):
        raise ValueError("Source snapshot must be an object")
    if (value.get("format"), value.get("from"), value.get("until")) != (
        FORMAT, first.isoformat(), last.isoformat()
    ):
        raise ValueError("Source snapshot version or date window mismatch")
    records = value["meetings"]
    if not isinstance(records, list) or value["count"] != len(records):
        raise ValueError("Source snapshot count mismatch")
    seen = set()
    for rec in records:
        if not isinstance(rec,dict):raise ValueError("Invalid meeting record")
        key = str(rec.get("issueID", ""))
        if not ISSUE_ID.fullmatch(key) or key in seen:
            raise ValueError("Source snapshot contains invalid/duplicate meeting")
        if not first <= dt.date.fromisoformat(rec["date"]) <= last:
            raise ValueError("Source snapshot contains out-of-window meeting")
        seen.add(key)
    return records


def load_month(root, first, last):
    with gzip.open(month_path(root,first),"rt",encoding="utf-8") as fh:
        return validate(json.load(fh),first,last)


def collect(start,end,root,client=None):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    client=client if client is not None else NDLClient()
    failures=[]
    for first,last in month_ranges(start,end):
        path=month_path(root,first)
        if path.exists():
            try:
                records=load_month(root,first,last)
                print(f"ARCHIVE_REUSE {first} {last} {len(records)}",flush=True)
                continue
            except (OSError,EOFError,ValueError,KeyError,TypeError) as exc:
                print(f"ARCHIVE_REPLACE {first} {type(exc).__name__}",flush=True)
                path.unlink()
        try:
            records=list(iter_meetings(client,first,last))
            value={"format":FORMAT,"from":first.isoformat(),"until":last.isoformat(),
                   "count":len(records),"meetings":records}
            validate(value,first,last)
            _,data=archive_bytes(value)
            write_atomic(path,data)
            print(f"ARCHIVE_MONTH {first} {last} {len(records)} {len(data)}",flush=True)
        except Exception as exc:
            # A failed partition never commits partial records. Keep all other
            # completed months and attempt later months independently.
            failures.append(first.isoformat())
            print(f"::warning::Archive month {first} failed: {type(exc).__name__}: {exc}",flush=True)
            # Respect a long explicit Retry-After instead of immediately making
            # subsequent requests within this annual job.
            if isinstance(exc,RuntimeError) and "pause longer" in str(exc):
                break
    missing=[first.isoformat() for first,last in month_ranges(start,end)
             if not month_path(root,first).exists()]
    if failures or missing:
        raise RuntimeError("Incomplete archival year; missing partitions: "+",".join(sorted(set(failures+missing))))


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--from-date",required=True,type=dt.date.fromisoformat)
    p.add_argument("--until-date",required=True,type=dt.date.fromisoformat)
    p.add_argument("--output",required=True,type=Path)
    args=p.parse_args();collect(args.from_date,args.until_date,args.output)

if __name__=="__main__":
    main()
