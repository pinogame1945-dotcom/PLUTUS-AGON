#!/usr/bin/env python3
"""80 calendar years; pinned archived input and coverage comparison against v5."""
import argparse,datetime as dt,json,os,re,tempfile
from pathlib import Path
from trends_core import month_ranges
from trends_archive import month_path
from trends_stopwords import RANKING_STOP,AUDITED_RANK_ONLY,AUDIT_PROTECTED
from trends_normalize import ANALYSIS_REVISION

RAW_RUN=52753397773
BASELINE_RUN=52924030646
PREFIX="diet-trends-normalized-v6-"
YEARS=range(1947,2027)
RAW_PATTERN=re.compile(r"diet-trends-raw-v1-(\d{4})-\d+-(?:first|retry)$")
FOCUS=("森友学園","加計学園","袴田","袴田事件","安倍","安倍晋三","高市","高市早苗","林","菅","むつ","母体行","人勧","伺い","始め","取り")
def read(path):return json.loads(Path(path).read_text(encoding="utf-8"))
def require(test,message):
    if not test:raise ValueError(message)
def load_lines(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
def expected_period(year):
    require(year in YEARS,"Invalid year")
    return {"from":f"{year}-01-01","until":f"{year}-12-"+("30" if year==2026 else "31")}
def plan(raw_rows,v5_rows):
    require(ANALYSIS_REVISION==6,"Wrong analysis revision")
    raw={}
    for row in raw_rows:
        m=RAW_PATTERN.fullmatch(row["name"])
        if m and not row["expired"]:
            y=int(m[1]);require(y not in raw,"Duplicate raw year");raw[y]=row
    base={}
    for row in v5_rows:
        m=re.fullmatch(r"diet-trends-normalized-v5-(\d{4})",row["name"])
        if m and not row["expired"]:
            y=int(m[1]);require(y not in base,"Duplicate v5 year");base[y]=row
    require(set(raw)==set(base)==set(YEARS),"Missing archive/baseline year")
    entries=[]
    for y in YEARS:
        for r in (raw[y],base[y]):
            require(type(r["id"]) is int and r["id"]>0,"Invalid artifact ID")
        entries.append({"year":y,"raw_name":raw[y]["name"],"raw_id":raw[y]["id"],
                        "baseline_name":base[y]["name"],"baseline_id":base[y]["id"]})
    return {"include":entries}
def emit(name,val):
    with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as f:print(f"{name}={val}",file=f)
def validate_baseline(b,y,raw_id):
    require(b.get("normalization",{}).get("version")==5,"Not v5 baseline")
    require(b.get("source_mode")=="archive" and b.get("api_requests")==0,"Baseline not archival")
    require(b.get("period")==expected_period(y),"Period mismatch")
    snap=b.get("source_snapshot",{})
    require(snap.get("run_id")==RAW_RUN and snap.get("raw_artifact_id")==raw_id,"Raw provenance mismatch")
    for k in ("meetings","speech_records","analyzed_speeches","baseline_tokens"):
        require(type(b.get(k)) is int and b[k]>0,"Invalid source counts: "+k)
def validate_result(result,baseline,snapshot):
    require(result["normalization"]["version"]==6,"Revision mismatch")
    require(result["source_mode"]=="archive" and result["api_requests"]==0,"Live API forbidden")
    require(result["period"]==baseline["period"] and result["source_snapshot"]==snapshot,"Provenance mismatch")
    for k in ("meetings","speech_records"):
        require(result[k]==baseline[k],"Raw coverage changed: "+k)
    d=result["normalization"]["diagnostics"]
    # Person-name tokens extend the denominator. All other nouns and prior
    # analyzed speeches must match v5 exactly, including the historical spelling rules.
    require(result["baseline_tokens"]-d.get("person_baseline_tokens",0)==baseline["baseline_tokens"],"Nonperson baseline changed")
    require(result["analyzed_speeches"]-d.get("person_only_speeches",0)==baseline["analyzed_speeches"],"Prior speech coverage changed")
    require(result["stopword_policy"]["ranking_only"]==sorted(RANKING_STOP),"Rank policy mismatch")
    for k in ("members","caucuses","meeting_types","member_tokens","caucus_tokens"):
        require(type(result[k]) is int and result[k]>=0,"Invalid entity coverage: "+k)
def word_index(public):
    index=read(public/"index.json")
    fields=index["word_index_fields"]
    rows=read(public/"words/index.json")
    result={r[fields.index("word")]:dict(zip(fields,r)) for r in rows}
    require(len(result)==len(rows)==index["word_count"],"Word index coverage mismatch")
    return index,result
def reanalyze(year,raw,baseline_root,out,raw_id,baseline_id):
    from benchmark_trends_metrics import run
    raw,baseline_root,out=map(Path,(raw,baseline_root,out))
    b=read(baseline_root/"summary.json")
    validate_baseline(b,year,raw_id)
    require(raw_id>0 and baseline_id>0,"Invalid artifact IDs")
    first=dt.date.fromisoformat(b["period"]["from"]);last=dt.date.fromisoformat(b["period"]["until"])
    expected={month_path(raw,a).name for a,_ in month_ranges(first,last)}
    require({p.name for p in raw.glob("*.json.gz")}==expected,"Archived month coverage mismatch")
    snap={"run_id":RAW_RUN,"raw_artifact_id":raw_id,"baseline_run_id":BASELINE_RUN,
          "baseline_artifact_id":baseline_id,"baseline_revision":5}
    require(not out.exists(),"Refusing output overwrite")
    with tempfile.TemporaryDirectory(prefix="agon-v6-offline-") as work:
        run(first,last,Path(work),out,raw_archive=raw,source_snapshot=snap)
    result=read(out/"summary.json")
    validate_result(result,b,snap)
    index,words=word_index(out/"public")
    old_index,old_words=word_index(baseline_root/"public")
    require(index["analysis_revision"]==6 and index["source_snapshot"]==snap and
            index["period"]==b["period"] and index["tokens"]==result["baseline_tokens"] and
            index["meetings"]==b["meetings"] and index["speech_records"]==b["speech_records"],
            "Public manifest coverage mismatch")
    require(index["ranking_excluded_labels"]==sorted(RANKING_STOP),"Public rank policy mismatch")
    require(index["entity_count"]=={"members":result["members"],"caucuses":result["caucuses"],"committees":result["meeting_types"]},"Entity coverage mismatch")
    require(sum(index["month_tokens"])==index["tokens"],"Monthly baseline mismatch")
    require(all(r[1] not in RANKING_STOP for key in ("top_frequent","top_phrases","top_widespread_members","top_widespread_meetings") for r in index[key]),"Rank exclusion leaked")
    # Terms explicitly marked rank-only or rescued must remain searchable if
    # they were already retained in v5. Check the focused historical samples.
    required=set(old_words)&(AUDITED_RANK_ONLY|AUDIT_PROTECTED)
    missing=required-set(words)
    require(not missing,"Reviewed search/keep terms lost: "+str(sorted(missing)))
    person=read(out/"public/words/person-names.json")
    require(len(person["rows"])==index["person_name_candidates"]["count"]==result["normalization"]["person_pos_retained_labels"],"Name evidence coverage mismatch")
    ordered=list(words)
    require(all(0<=i<len(ordered) and 0<n<=words[ordered[i]]["count"] for i,n in person["rows"]),"Person evidence invalid")
    d=result["normalization"]["diagnostics"]
    audit={"year":year,"v5_baseline_tokens":b["baseline_tokens"],"v6_baseline_tokens":result["baseline_tokens"],"person_baseline_tokens":d.get("person_baseline_tokens",0),
           "person_only_speeches":d.get("person_only_speeches",0),"speech_records":result["speech_records"],
           "meetings":result["meetings"],"v5_retained":len(old_words),"v6_retained":len(words),
           "reviewed_retained":len(required),"person_candidate_labels":len(person["rows"]),"api_requests":0,
           "entity_deltas":{k:result[k]-b[k] for k in ("members","caucuses","meeting_types","member_tokens","caucus_tokens")},
           "focus":{w:{"v5":old_words.get(w,{}).get("count"),"v6":words.get(w,{}).get("count")} for w in FOCUS}}
    (out/"v6-audit.json").write_text(json.dumps(audit,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("V6_ARCHIVE_VERIFIED "+json.dumps(audit,ensure_ascii=False),flush=True)
def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="mode",required=True)
    q=sub.add_parser("plan");q.add_argument("--raw-list",required=True);q.add_argument("--v5-list",required=True)
    q=sub.add_parser("year");q.add_argument("--year",type=int,required=True);q.add_argument("--raw",required=True);q.add_argument("--baseline",required=True);q.add_argument("--output",required=True);q.add_argument("--raw-id",type=int,required=True);q.add_argument("--baseline-id",type=int,required=True)
    q=sub.add_parser("missing");q.add_argument("--names",required=True);q.add_argument("--final",action="store_true")
    a=p.parse_args()
    if a.mode=="plan":
        matrix=plan(load_lines(a.raw_list),load_lines(a.v5_list))
        emit("matrix",json.dumps(matrix,separators=(",",":")));emit("count",len(matrix["include"]))
    elif a.mode=="year":reanalyze(a.year,a.raw,a.baseline,a.output,a.raw_id,a.baseline_id)
    else:
        matrix=json.loads(os.environ["PLANNED_MATRIX"])
        names=set(Path(a.names).read_text().splitlines())
        missing=[r for r in matrix["include"] if PREFIX+str(r["year"]) not in names]
        emit("matrix",json.dumps({"include":missing},separators=(",",":")));emit("count",len(missing))
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:
            print(f"## {'Final' if a.final else 'First pass'} v6: {80-len(missing)}/80 years\n",file=f)
            if missing:print("Missing: "+", ".join(str(r["year"]) for r in missing),file=f)
        if a.final: require(not missing,"Incomplete v6 annual artifacts")
if __name__=="__main__":main()
