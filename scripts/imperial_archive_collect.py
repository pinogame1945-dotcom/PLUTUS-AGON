#!/usr/bin/env python3
"""Imperial Diet full raw archive: verified monthly checkpoints, no analysis."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import time
import urllib.error

from trends_core import NDLClient, NDL_API, NDL_LIST, SPEECH_ID, month_ranges, write_atomic
from trends_archive import collect, load_month, month_path

API = "https://teikokugikai-i.ndl.go.jp/api/emp/meeting"
LIST_API = API+"_list"
START, END = 1890, 1947
REUSE_ORIGINS = {1890:52999174077, 1905:53001949129, 1925:53001949129,
                 1937:53001949129, 1944:53001949129}

def date_window(year):
    # 1890 pilot was explicitly counted across the entire calendar year,
    # but the first Imperial Diet convened in November.
    return dt.date(year,11 if year==1890 else 1,1),dt.date(year,12,31)

def snapshot(root, year):
    first,last=date_window(year)
    months=[];seen=set();speeches=set()
    for begin,end in month_ranges(first,last):
        path=month_path(root,begin)
        records=load_month(root,begin,end)
        count=0
        for m in records:
            issue=m["issueID"]
            if issue in seen:raise ValueError("Duplicate meeting across months: "+issue)
            seen.add(issue)
            for s in m.get("speechRecord") or []:
                sid=s["speechID"]
                if not SPEECH_ID.fullmatch(sid) or not sid.startswith(issue+"_") or sid in speeches:
                    raise ValueError("Invalid/duplicate speech ID: "+str(sid))
                speeches.add(sid);count+=1
        payload=path.read_bytes()
        months.append({"file":path.name,"bytes":len(payload),"sha256":hashlib.sha256(payload).hexdigest(),
                       "meetings":len(records),"speech_records":count})
    return {"calendar_year":year,"period":{"from":first.isoformat(),"until":last.isoformat()},
            "meetings":len(seen),"speech_records":len(speeches),
            "raw_gzip_bytes":sum(m["bytes"] for m in months),"months":months}

def verify_existing(root, year):
    path=root/"manifest.json"
    manifest=json.loads(path.read_text(encoding="utf-8"))
    actual=snapshot(root,year)
    for key,value in actual.items():
        if manifest.get(key)!=value:raise ValueError("Existing manifest mismatch: "+key)
    if manifest.get("api")!=API or manifest.get("list_api")!=LIST_API:
        raise ValueError("Wrong archival source")
    if manifest.get("expected_calendar_year_meetings")!=actual["meetings"] or not actual["speech_records"]:
        raise ValueError("Existing coverage mismatch")
    return manifest

def output(**rows):
    p=os.environ.get("GITHUB_OUTPUT")
    if p:
        with open(p,"a",encoding="utf-8") as f:
            for k,v in rows.items():f.write(f"{k}={v}\n")

def report(marker,manifest,reuse=False):
    info={k:v for k,v in manifest.items() if k!="months"}
    info["reused"]=reuse
    print(marker+" "+json.dumps(info,ensure_ascii=False),flush=True)

class ArchiveClient(NDLClient):
    def __init__(self, stop):
        super().__init__(interval=3.0)
        self.stop=stop
    def page(self, params, *, listing=False):
        try:
            return super().page(params,listing=listing)
        except Exception as exc:
            msg=str(exc)
            # Stop the entire chain if NDL asks us to pause or remains busy.
            # Ordinary transient errors still benefit from monthly checkpoints.
            if "pause longer" in msg or "remains busy" in msg or (
                isinstance(exc,urllib.error.HTTPError) and exc.code in (429,503)
            ):
                self.stop.touch()
                raise RuntimeError("NDL requested a pause longer than collection window; resume later") from exc
            raise

def repair_checkpoint(root,year):
    # If there was a manifest, remove a corrupted/mismatching partition
    # rather than trusting a structurally valid but hash-mismatched file.
    p=root/"manifest.json"
    previous={}
    if p.exists():
        try:
            old=json.loads(p.read_text(encoding="utf-8"))
            if old.get("calendar_year")==year and old.get("api")==API:
                previous={m["file"]:m for m in old["months"]}
        except (OSError,ValueError,KeyError,TypeError):pass
        p.unlink()
    first,last=date_window(year)
    for begin,end in month_ranges(first,last):
        path=month_path(root,begin)
        if not path.exists():continue
        try:
            records=load_month(root,begin,end)
            if path.name in previous:
                info=previous[path.name];data=path.read_bytes()
                if hashlib.sha256(data).hexdigest()!=info["sha256"] or len(records)!=info["meetings"]:
                    raise ValueError("Checkpoint hash/count mismatch")
        except (OSError,EOFError,ValueError,KeyError,TypeError) as exc:
            print("ID_ARCHIVE_REPAIR",path.name,type(exc).__name__,flush=True)
            path.unlink()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("year",type=int)
    p.add_argument("--root",type=Path,default=Path("raw"))
    args=p.parse_args();year=args.year
    assert START<=year<=END
    assert (NDL_API,NDL_LIST)==(API,LIST_API)
    root=args.root/str(year);root.mkdir(parents=True,exist_ok=True)
    stop=args.root/"STOP"
    if stop.exists():raise RuntimeError("NDL pause marker present; resume later")
    if (root/"manifest.json").exists():
        try:
            manifest=verify_existing(root,year)
            report("ID_FULL_YEAR_VERIFIED",manifest,True)
            output(reused="true",complete="true")
            return
        except (OSError,EOFError,ValueError,KeyError,TypeError) as exc:
            print("ID_FULL_RECHECK",year,type(exc).__name__,str(exc),flush=True)
    repair_checkpoint(root,year)
    first,last=date_window(year)
    client=ArchiveClient(stop)
    # Keep rate limits across separate year steps as well as inside jobs.
    time.sleep(3)
    expected=int(client.page({"from":str(dt.date(year,1,1)),"until":str(last),
                             "startRecord":1,"maximumRecords":1},listing=True)["numberOfRecords"])
    if expected<=0:raise ValueError("Unexpected empty Imperial Diet calendar year")
    collect(first,last,root,client)
    actual=snapshot(root,year)
    if actual["meetings"]!=expected or not actual["speech_records"]:
        raise ValueError(f"Annual count mismatch: {actual['meetings']}/{expected}")
    manifest={"source":"Imperial Diet NDL API","api":API,"list_api":LIST_API,
              "expected_calendar_year_meetings":expected,**actual,
              "requests":client.requests,"wire_bytes":client.wire_bytes,
              "decoded_bytes":client.decoded_bytes,"collector_commit":os.environ.get("GITHUB_SHA")}
    write_atomic(root/"manifest.json",(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n").encode("utf-8"))
    verify_existing(root,year)
    report("ID_FULL_YEAR_VERIFIED",manifest)
    output(reused="false",complete="true")

if __name__=="__main__":
    main()
