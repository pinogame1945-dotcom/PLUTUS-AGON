#!/usr/bin/env python3
"""Compare every ID-0.13.1 year and feature ranking to immutable ID-0.12.0."""
from collections import Counter
import json
from pathlib import Path
from imperial_history_id131 import YEARS, PREFIX, load_year, build
from imperial_id131_policy import ID13_RANK_ONLY, PROTECTED_REVIEW, extra_display_stop, ORTHOGRAPHY, RANK_REVIEW_SNAPSHOT

def read(p):return json.loads(p.read_text(encoding="utf-8"))
def olddir(y):return Path("baseline")/f"imperial-diet-id-0.12.0-year-{y}"
def newdir(y):return Path("batch")/f"{PREFIX}{y}"
def counts(p):return {r[0]:r[1] for r in read(p/"public/words/index.json")}
def top(d):return [v["word"] for v in d["distinctive"]]
def main():
    annual={y:load_year(Path("batch"),y) for y in YEARS}
    cross=Path("id131-history")
    index=build(annual,cross)
    oldtot=Counter();newtot=Counter();oldcontrols=Counter();newcontrols=Counter()
    all_y=[];old_flags=Counter();new_flags=Counter();dynamic=set()
    for y in YEARS:
        p,q=olddir(y),newdir(y)
        a,b=read(p/"year-audit.json"),read(q/"year-audit.json")
        assert a["version"]=="ID-0.12.0" and b["version"]=="ID-0.13.1" and a["year"]==b["year"]==y
        assert a["provenance"]["rules_blob"]=="3bab0ed9085a300486d999d81aa7e6b280e8453c"
        for k in ("source_run","source_artifact","source_manifest_sha256"):
            assert a["provenance"][k]==b["provenance"][k],(y,k)
        assert (a["speech_records"],a["meetings"])==(b["speech_records"],b["meetings"]),(y,"source changed")
        assert abs(b["baseline_tokens"]/a["baseline_tokens"]-1)<=0.06,(y,"denominator changed by >6%")
        assert abs(b["analyzed_speeches"]/a["analyzed_speeches"]-1)<=0.03,(y,"analysis volume changed by >3%")
        assert a["literal_source_counts"]==b["literal_source_counts"],(y,"literal source counts changed")
        assert a["literal_retained_counts"]==b["literal_retained_counts"],(y,"literal retained counts changed")
        ix=read(q/"public/index.json"); assert ID13_RANK_ONLY<=set(ix["ranking_excluded_labels"])
        for k in ("top_frequent","top_phrases","top_widespread_members","top_widespread_meetings"):
            assert not any(extra_display_stop(r[1]) for r in ix[k]),(y,k)
        before=read(Path("_oldsite/imperial-site/data/years")/f"{y}.json")
        after=read(cross/"years"/f"{y}.json")
        assert before["year"]==after["year"]==y and len(before["distinctive"])==100
        for kind in ("distinctive","frequent","rising_yoy","rising_5y","newly_retained","concentrated"):
            assert not any(extra_display_stop(r["word"]) for r in after[kind]),(y,kind)
        assert [(r["word"],r["count"]) for r in after["frequent"][:50]]==[(r[1],r[2]) for r in ix["top_frequent"]],(y,"frequency mismatch")
        bw,aw=counts(p),counts(q)
        assert not {"麦酒","麥酒"} & aw.keys(),(y,"beer alias split")
        for w in PROTECTED_REVIEW:oldcontrols[w]+=bw.get(w,0);newcontrols[w]+=aw.get(w,0)
        flags=[w for w in top(before) if extra_display_stop(w)]
        remainder=[w for w in top(after) if extra_display_stop(w)]
        old_flags.update(flags);new_flags.update(remainder);dynamic.update(ix.get("id13_dynamic_excluded_labels",[]))
        for k in ("speech_records","meetings","baseline_tokens","analyzed_speeches","retained_words","blocked_morphemes"):
            oldtot[k]+=a[k];newtot[k]+=b[k]
        newtot["id13_particle_blocks"]+=b.get("id13_particle_blocks",0)
        all_y.append({"year":y,"old_tokens":a["baseline_tokens"],"new_tokens":b["baseline_tokens"],"old_analyzed_speeches":a["analyzed_speeches"],"new_analyzed_speeches":b["analyzed_speeches"],"old_retained":a["retained_words"],"new_retained":b["retained_words"],"old_flagged":flags,"new_flagged":remainder,"particle_blocks":b.get("id13_particle_blocks",0),"old_feature_top100":top(before),"new_feature_top100":top(after)})
    assert oldtot["speech_records"]==newtot["speech_records"]==1747478
    assert oldtot["meetings"]==newtot["meetings"]==26143 and len(all_y)==58
    assert not new_flags
    controls={w:{"before":oldcontrols[w],"after":newcontrols[w],"delta":newcontrols[w]-oldcontrols[w]} for w in sorted(PROTECTED_REVIEW)}
    # Do not silently erase genuine vocabulary; review any large protected-word losses.
    severe={w:r for w,r in controls.items() if r["before"]>=100 and r["after"]<r["before"]*.5}
    assert not severe,("Severe protected vocabulary regression",severe)
    assert newcontrols["ビール"]>=oldcontrols["ビール"]*.9,("Beer restoration under 90%",controls["ビール"])
    result={"period":[1890,1947],"versions":["ID-0.12.0","ID-0.13.1"],"complete_years":58,"source_review_snapshot":RANK_REVIEW_SNAPSHOT,"before":dict(oldtot),"after":dict(newtot),"baseline_delta":newtot["baseline_tokens"]-oldtot["baseline_tokens"],"baseline_delta_percent":100*(newtot["baseline_tokens"]/oldtot["baseline_tokens"]-1),"old_flagged_feature_slots":sum(old_flags.values()),"new_flagged_feature_slots":sum(new_flags.values()),"old_flagged_words":dict(old_flags),"dynamic_excluded_labels":sorted(dynamic),"fixed_rank_only_labels":sorted(ID13_RANK_ONLY),"glyph_map":ORTHOGRAPHY,"controls":controls,"years":all_y,"note":"Rule matches are not a measured error rate; remaining unfamiliar terms require editorial inspection. No Pages publication."}
    out=Path("batch-review");out.mkdir(exist_ok=True)
    (out/"comparison.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("ID131_INTEGRATION_VERIFIED "+json.dumps({k:result[k] for k in ["complete_years","before","after","baseline_delta","baseline_delta_percent","old_flagged_feature_slots","new_flagged_feature_slots"]}|{"dynamic_excluded_count":len(dynamic),"static_excluded_count":len(ID13_RANK_ONLY)},ensure_ascii=False),flush=True)
    for row in all_y:
        print("ID131_YEAR "+json.dumps({k:row[k] for k in ("year","old_tokens","new_tokens","old_flagged","particle_blocks")}|{"old_top10":row["old_feature_top100"][:10],"new_top10":row["new_feature_top100"][:10]},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
