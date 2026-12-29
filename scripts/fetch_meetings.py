#!/usr/bin/env python3
"""Download a bounded Diet session from NDL. Raw record cache stays local."""
import argparse, json, pathlib, time, urllib.parse, urllib.request
ROOT=pathlib.Path(__file__).resolve().parents[1]
def fetch(params):
    url='https://kokkai.ndl.go.jp/api/meeting?'+urllib.parse.urlencode(params)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url,timeout=45) as f: return json.load(f)
        except Exception:
            if attempt==2: raise
            time.sleep(2**attempt)
def main():
    p=argparse.ArgumentParser();p.add_argument('--session',type=int,default=222);p.add_argument('--from-date',default='2026-10-05');p.add_argument('--until-date',default='2026-12-23');args=p.parse_args()
    cache=ROOT/'.cache';cache.mkdir(exist_ok=True); dest=cache/f'meetings-{args.session}.json'
    params={'recordPacking':'json','maximumRecords':10,'from':args.from_date,'until':args.until_date,'sessionFrom':args.session,'sessionTo':args.session}
    records=[]; start=1; total=None
    while start:
        d=fetch(dict(params,startRecord=start));total=d['numberOfRecords'];records.extend(d['meetingRecord']);print(f'NDL meetings: {len(records)}/{total}',flush=True);start=d.get('nextRecordPosition');time.sleep(1)
    ids={m['issueID'] for m in records};assert len(ids)==len(records)==total
    dest.write_text(json.dumps({'scope':vars(args),'total':total,'meetings':records},ensure_ascii=False),encoding='utf-8');print(f'Saved local cache: {len(records)} meetings; {sum(len(m.get("speechRecord",[])) for m in records)} records',flush=True)
if __name__=='__main__':main()
