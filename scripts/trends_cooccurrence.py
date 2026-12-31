#!/usr/bin/env python3
"""Pilot: true within-speech co-occurrence on archived NDL records using v5 terms."""
import argparse
from collections import Counter, defaultdict
import datetime as dt
import json
import math
from pathlib import Path

from trends_core import month_ranges
from trends_archive import load_month
from trends_metrics import MetricsTerms, prepare_meeting, source_url
from trends_history import read, write, expected_period, check
from history_explore import THEMES

MIN_JOINT=10
MIN_LIFT=1.3
TOP_RELATED=30
CANDIDATES=1000
ANCHOR_PER_RANK=25


def eligible_pairs(terms,anchors,candidates):
    hits=set(terms).intersection(candidates)
    for a in sorted(hits.intersection(anchors)):
        for b in hits:
            # A nested phrase is not independent evidence of a related topic.
            if a!=b and a not in b and b not in a:
                yield a,b


def rank_pairs(pairs,speech_counts,examples,anchors,N):
    by_anchor=defaultdict(list)
    for (a,b),joint in pairs.items():
        check(joint<=min(speech_counts[a],speech_counts[b]),"Joint count exceeds marginal")
        if joint<MIN_JOINT:continue
        cond=joint/speech_counts[a];background=speech_counts[b]/N;lift=cond/background
        if lift<MIN_LIFT:continue
        by_anchor[a].append({"word":b,"joint_speeches":joint,"conditional_pct":round(100*cond,3),
                            "background_pct":round(100*background,3),"lift":round(lift,4),
                            "score":round(joint*math.log2(lift),4),"example":examples[(a,b)]})
    return {a:{"anchor_speeches":speech_counts[a],"related":sorted(by_anchor[a],key=lambda r:(-r["score"],-r["joint_speeches"],r["word"]))[:TOP_RELATED]}
            for a in sorted(anchors)}


def run(year,raw,v5,history,output,raw_id):
    summary=read(v5/"summary.json");manifest=read(v5/"public/index.json")
    check(summary["normalization"]["version"]==5 and manifest["analysis_revision"]==5,"Not v5")
    check(summary["period"]==manifest["period"]==expected_period(year),"Period mismatch")
    check(summary["source_snapshot"]["raw_artifact_id"]==raw_id and summary["source_mode"]=="archive","Raw provenance mismatch")
    fields=manifest["word_index_fields"]
    rows={r[fields.index("word")]:dict(zip(fields,r)) for r in read(v5/"public/words/index.json")}
    excluded=set(manifest["ranking_excluded_labels"])
    allowed=set(rows)-excluded
    ranks=read(history)
    check(ranks["year"]==year,"Historical rank year mismatch")
    anchors={r["word"] for kind in ("distinctive","rising_yoy","rising_5y","newly_retained","concentrated") for r in ranks[kind][:ANCHOR_PER_RANK]}
    anchors.update(r[1] for r in manifest["top_frequent"][:50])
    anchors.update(w for _,ww in THEMES for w in ww)
    anchors.intersection_update(allowed)
    candidates=set(sorted(allowed,key=lambda w:(-rows[w]["speech_count"],w))[:CANDIDATES])|anchors
    tokenizer=MetricsTerms(); speech_counts=Counter();counts=Counter();pairs=Counter();examples={};example_score={}
    meetings=set();speech_records=0;N=0;tokens=0
    first=dt.date.fromisoformat(summary["period"]["from"]);last=dt.date.fromisoformat(summary["period"]["until"])
    for start,end in month_ranges(first,last):
        for meeting in load_month(raw,start,end):
            mid=meeting["issueID"]
            check(mid not in meetings,"Duplicate meeting");meetings.add(mid)
            speech_records+=len(meeting.get("speechRecord") or [])
            result=prepare_meeting(meeting,tokenizer)
            for s in result["speeches"]:
                N+=1;tokens+=s["tokens"]
                terms={w:n for w,n in s["terms"].items() if w in candidates}
                counts.update(terms);speech_counts.update(terms.keys())
                for a,b in eligible_pairs(terms,anchors,candidates):
                    pair=(a,b);pairs[pair]+=1;score=terms[a]+terms[b]
                    if score>example_score.get(pair,0):
                        example_score[pair]=score
                        examples[pair]={"date":meeting["date"],"speaker":s["speaker"],
                                       "url":source_url(s.get("speechURL"),s["speechID"])}
        print("COOC_MONTH",year,start.month,N,flush=True)
    check((len(meetings),speech_records,N,tokens)==tuple(summary[k] for k in ("meetings","speech_records","analyzed_speeches","baseline_tokens")),"Coverage changed")
    for w in candidates:
        check(counts[w]==rows[w]["count"] and speech_counts[w]==rows[w]["speech_count"],f"V5 word mismatch: {w}")
    out={"schema":1,"analysis_revision":5,"year":year,"source_snapshot":summary["source_snapshot"],
         "analyzed_speeches":N,"candidate_terms":len(candidates),"anchor_terms":len(anchors),
         "min_joint_speeches":MIN_JOINT,"min_lift":MIN_LIFT,
         "method":"発言単位の同時出現（v5で収録・ランキング対象の語）。1発言内の同語重複を1とし、部分文字列が包含関係にある組は除く。上位候補語に限定。リフトは条件付き出現率／全発言の出現率。スコアは共起発言数×log2(リフト)。",
         "anchors":rank_pairs(pairs,speech_counts,examples,anchors,N)}
    write(output,out)
    print("COOC_RESULT "+json.dumps({"year":year,"analyzed_speeches":N,"anchors":len(anchors),"candidates":len(candidates),
                                    "matched_pairs":sum(len(v["related"]) for v in out["anchors"].values())},ensure_ascii=False))
    for w in ("公害","消費税","宗教法人","原発","感染症","AI","自衛隊","復興"):
        if w in out["anchors"]:
            print("COOC_SAMPLE "+json.dumps({"year":year,"word":w,"related":[r["word"] for r in out["anchors"][w]["related"][:5]]},ensure_ascii=False))


def main():
    p=argparse.ArgumentParser();p.add_argument("--year",type=int,required=True);p.add_argument("--raw",type=Path,required=True)
    p.add_argument("--v5",type=Path,required=True);p.add_argument("--history",type=Path,required=True);p.add_argument("--raw-id",type=int,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();run(a.year,a.raw,a.v5,a.history,a.output,a.raw_id)
if __name__=="__main__":main()
