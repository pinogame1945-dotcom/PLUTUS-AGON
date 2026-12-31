"""Export v5 rank audit with exact meeting threshold; no raw/API/site changes."""
import argparse, csv, json, math
from collections import defaultdict, Counter
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from trends_history import YEARS, load_year, rate, MIN_COUNT, MIN_MEETINGS, MIN_REFERENCE_YEARS

def run(source, output):
    output.mkdir(parents=True, exist_ok=False)
    annual={y:load_year(source,y) for y in YEARS}
    ex=annual[YEARS[0]]['excluded']
    assert all(a['excluded']==ex for a in annual.values())
    observations=defaultdict(list)
    for y,a in annual.items():
        for w,(c,m,i) in a['words'].items():
            observations[w].append((y,c,m))
    assert len(observations)==148966
    assert sum(len(v) for v in observations.values())==1538908
    assert sum(a['speech_records'] for a in annual.values())==11275047
    F=defaultdict(list); D=defaultdict(list)
    for w,vals in observations.items():
        total=sum(c for y,c,m in vals)
        denom=sum(annual[y]['tokens'] for y,c,m in vals)
        for y,c,m in vals:
            F[y].append((w,c,m,float(c)))
            if len(vals)-1<MIN_REFERENCE_YEARS or c<MIN_COUNT or m<MIN_MEETINGS: continue
            a=rate(c,annual[y]['tokens']);b=rate(total-c,denom-annual[y]['tokens'])
            lift=a/b
            if lift>=1.5 and a>b:
                D[y].append((w,c,m,round((a-b)*math.log2(lift),6)))
    counts=Counter()
    with (output/'rank_rows.csv').open('w',encoding='utf-8-sig',newline='') as f:
        wr=csv.writer(f);wr.writerow(['year','ranking','rank','word','count','meeting_count','score','existing_excluded'])
        for y in YEARS:
            for typ, data in [('frequency',F),('distinctive',D)]:
                order=sorted(data[y],key=lambda t:(-t[3],-t[1],t[0]))
                for label, lst in [(typ+'_unfiltered',order),(typ,[r for r in order if r[0] not in ex])]:
                    assert len(lst)>=500,(y,label,len(lst))
                    for rank,(w,c,m,s) in enumerate(lst[:500],1):
                        wr.writerow([y,label,rank,w,c,m,s,int(w in ex)])
                        counts[label]+=1
    assert all(c==40000 for c in counts.values())
    info={'source_run':52924030646,'years':len(annual),'rank_rows':dict(counts),'existing_excluded':sorted(ex),'all_retained_word_count':len(observations),'all_retained_word_year_rows':sum(len(v) for v in observations.values()),'minimum_distinctive_meetings':MIN_MEETINGS,'minimum_distinctive_count':MIN_COUNT}
    (output/'summary.json').write_text(json.dumps(info,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(info,ensure_ascii=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();run(a.source,a.output)
