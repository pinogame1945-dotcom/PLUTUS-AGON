#!/usr/bin/env python3
"""Download a bounded Diet session from NDL. Raw record cache stays local."""
import argparse, json, pathlib, time, urllib.parse, urllib.request
from sources import CACHE
def fetch(params):
    url='https://kokkai.ndl.go.jp/api/meeting?'+urllib.parse.urlencode(params)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url,timeout=45) as f: return json.load(f)
        except Exception:
            if attempt==2: raise
            time.sleep(2**attempt)
def main():
    p=argparse.ArgumentParser();p.add_argument('--session',type=int,required=True);p.add_argument('--from-date',required=True);p.add_argument('--until-date',required=True);args=p.parse_args()
    cache=CACHE;cache.mkdir(parents=True,exist_ok=True); dest=cache/f'meetings-{args.session}.json'
    params={'recordPacking':'json','maximumRecords':10,'from':args.from_date,'until':args.until_date,'sessionFrom':args.session,'sessionTo':args.session}
    records=[]; start=1; total=None
    while start:
        d=fetch(dict(params,startRecord=start))
        if total is not None and d['numberOfRecords']!=total:raise ValueError('NDL total changed during pagination; retry next run')
        total=d['numberOfRecords'];records.extend(d.get('meetingRecord') or []);print(f'NDL meetings: {len(records)}/{total}',flush=True)
        previous=start;start=d.get('nextRecordPosition');start=int(start) if start else None
        if start is not None and start<=previous:raise ValueError('NDL page position did not advance')
        if start:time.sleep(1)
    ids={m['issueID'] for m in records}
    if len(ids)!=len(records) or len(records)!=total:raise ValueError('NDL duplicate or missing meeting records')
    if any(int(m['session'])!=args.session or not args.from_date<=m['date']<=args.until_date for m in records):raise ValueError('NDL returned a meeting outside the requested scope')
    dest.write_text(json.dumps({'scope':vars(args),'total':total,'meetings':records},ensure_ascii=False),encoding='utf-8');print(f'Saved local cache: {len(records)} meetings; {sum(len(m.get("speechRecord",[])) for m in records)} records',flush=True)
if __name__=='__main__':main()
