#!/usr/bin/env python3
"""Verify ID-0.19.0 vs immutable ID-0.18.0, same corpus and denominators."""
from collections import Counter
from pathlib import Path
import json
from imperial_history_id19 import YEARS,PREFIX,load_year,build
from imperial_history_id18 import load_year as load_parent
from imperial_id19_policy import (BASE18_BLOB,ID19_RANK_ONLY,NEW_RANK_ONLY,REVIEWED19,ALIASES19,ID19_TERMS,FULL19,CONTEXT19,PROTECTED_REVIEW,PRESERVE19,HOLD19,extra_display_stop,BOUNDARY19)
from imperial_id18_policy import PROTECTED_REVIEW as PARENT_PROTECTED
def read(p):return json.loads(p.read_text(encoding="utf-8"))
def counts(p):return {r[0]:r[1] for r in read(p/"public/words/index.json")}
def top(p):return [v["word"] for v in p["distinctive"]]
PRIOR_FIELDS=("speech_records","meetings","baseline_tokens","analyzed_speeches","literal_source_counts","literal_retained_counts","history_literal_source_counts","history_literal_retained_counts","id15_literal_source_counts","id15_literal_retained_counts","id15_literal_all_cleaned_counts","id16_literal_source_counts","id16_literal_retained_counts","id16_literal_all_cleaned_counts","id16_fuji_context","id17_literal_source_counts","id17_literal_retained_counts","id17_literal_all_cleaned_counts","id18_literal_source_counts","id18_literal_retained_counts","id18_literal_all_cleaned_counts","id18_context_removed","id18_context_removed_all_clean")
def compare_year(y,p,q):
    a,b=read(p/"year-audit.json"),read(q/"year-audit.json")
    assert a["year"]==b["year"]==y and a["version"]=="ID-0.18.0" and b["version"]=="ID-0.19.0"
    assert a["provenance"]["rules_blob"]==BASE18_BLOB
    for k in ("source_run","source_artifact","source_manifest_sha256"):assert a["provenance"][k]==b["provenance"][k],(y,k)
    for k in PRIOR_FIELDS:assert a[k]==b[k],(y,k,"prior immutable")
    exact=b["id19_literal_source_counts"];retained=b["id19_literal_retained_counts"]
    assert set(exact)==set(retained)==ID19_TERMS
    assert all(retained[w]==(n if n>=20 else 0) for w,n in exact.items()),(y,"ID19 retained")
    ix=read(q/"public/index.json")
    assert ID19_RANK_ONLY<=set(ix["ranking_excluded_labels"])
    for k in ("top_frequent","top_phrases","top_widespread_members","top_widespread_meetings"):
        assert not any(extra_display_stop(r[1]) for r in ix[k]),(y,k)
    bw,aw=counts(p),counts(q)
    assert not {"麦酒","麥酒"} & aw.keys()
    # Exact display-only labels must not be deleted through the stop list.
    # Recalculated full terms can change measured nested pruning; expose every
    # search count change rather than claiming mathematical invariance.
    diffs={w:[bw.get(w,0),aw.get(w,0)] for w in REVIEWED19 if bw.get(w,0)!=aw.get(w,0)}
    return a,b,bw,aw,diffs,ix
def main():
    annual={y:load_year(Path("batch"),y) for y in YEARS}
    cross=Path("id19-history");index=build(annual,cross)
    rows=[];before_flags=Counter();after_flags=Counter();reviewed_before=Counter();reviewed_after=Counter()
    oldtot=Counter();newtot=Counter();raw=Counter();kept=Counter();removed=Counter();raw_all=Counter();boundary=Counter();boundary_years={}
    control_pre=Counter();control_post=Counter();diffs_total=Counter();new_top=Counter()
    for y in YEARS:
        p=Path("baseline")/f"imperial-diet-id-0.18.0-year-{y}";q=Path("batch")/f"{PREFIX}{y}"
        # Load and validate every parent artifact, not merely its summary.
        load_parent(Path("baseline"),y)
        a,b,bw,aw,diffs,ix=compare_year(y,p,q)
        before=read(Path("prior-integrated/id18-history/years")/f"{y}.json")
        after=read(cross/"years"/f"{y}.json")
        old,new=top(before),top(after)
        assert len(old)==len(new)==200 and before["year"]==after["year"]==y
        for kind in ("distinctive","frequent","rising_yoy","rising_5y","newly_retained","concentrated"):
            assert not any(extra_display_stop(r["word"]) for r in after[kind]),(y,kind)
        assert [(r["word"],r["count"]) for r in after["frequent"][:50]]==[(r[1],r[2]) for r in ix["top_frequent"]],(y,"frequency mismatch")
        before_flags.update(w for w in old if extra_display_stop(w));after_flags.update(w for w in new if extra_display_stop(w))
        reviewed_before.update(w for w in old if w in REVIEWED19);reviewed_after.update(w for w in new if w in REVIEWED19)
        new_top.update(set(new)-set(old));diffs_total.update(diffs.keys())
        raw.update(b["id19_literal_source_counts"]);raw_all.update(b["id19_literal_all_cleaned_counts"]);kept.update(b["id19_literal_retained_counts"]);removed.update(b["id19_context_removed"])
        boundary.update(b["id19_boundary_removed"]);boundary_years[str(y)]=b["id19_boundary_removed"]
        for w in PROTECTED_REVIEW|PRESERVE19:
            control_pre[w]+=bw.get(w,0);control_post[w]+=aw.get(w,0)
        for k in ("speech_records","meetings","baseline_tokens","analyzed_speeches","retained_words"):
            oldtot[k]+=a[k];newtot[k]+=b[k]
        rows.append({"year":y,"old_feature_top100":old[:100],"new_feature_top100":new[:100],"old_feature_top200":old,"new_feature_top200":new,"new_entries":[w for w in new if w not in old],"old_exact_flags":[w for w in old if w in REVIEWED19],"search_differences":diffs,"id19_literal_source_counts":b["id19_literal_source_counts"],"id19_literal_retained_counts":b["id19_literal_retained_counts"],"id19_context_removed":b["id19_context_removed"]})
    assert len(rows)==58 and oldtot["speech_records"]==newtot["speech_records"]==1747478
    assert oldtot["meetings"]==newtot["meetings"]==26143
    assert oldtot["baseline_tokens"]==newtot["baseline_tokens"] and oldtot["analyzed_speeches"]==newtot["analyzed_speeches"]
    assert sum(reviewed_before.values())==45 and not reviewed_after and not after_flags,(reviewed_before,reviewed_after,after_flags)
    # Genuine previously protected vocabulary may not silently disappear.
    severe={w:[control_pre[w],control_post[w]] for w in PARENT_PROTECTED if w not in ID19_TERMS and control_pre[w]>=100 and control_post[w]<.5*control_pre[w]}
    assert not severe,("protected vocabulary regression",severe)
    result={"period":[1890,1947],"versions":["ID-0.18.0","ID-0.19.0"],"complete_years":58,"source_review_run":53163327484,"before":dict(oldtot),"after":dict(newtot),"baseline_delta":newtot["baseline_tokens"]-oldtot["baseline_tokens"],"old_flagged_top200_slots":sum(before_flags.values()),"new_flagged_top200_slots":sum(after_flags.values()),"old_reviewed_top200_slots":sum(reviewed_before.values()),"new_reviewed_top200_slots":sum(reviewed_after.values()),"old_flagged_top200_words":dict(before_flags),"reviewed_display_only_labels":sorted(REVIEWED19),"new_static_exclusions":sorted(NEW_RANK_ONLY),"rank_only_search_change_years":dict(diffs_total),"id19_restored_raw":dict(raw),"id19_restored_retained":dict(kept),"id19_restored_all_cleaned":dict(raw_all),"id19_context_removed":dict(removed),"id19_boundary_removed":dict(boundary),"id19_boundary_by_year":boundary_years,"full_terms":sorted(FULL19),"context_labels":sorted(CONTEXT19),"alias_map":ALIASES19,"judgment_hold":sorted(HOLD19),"new_feature_top200_slots":sum(new_top.values()),"new_feature_top200_words":dict(new_top),"controls":{w:{"before":control_pre[w],"after":control_post[w]} for w in sorted(PROTECTED_REVIEW|PRESERVE19)},"years":rows,"note":"Exact rank-only labels and source-attested replacements; boundary blocks require actual matching morpheme and source context; ambiguous cases held. Raw speech and denominator unchanged. No Pages publication."}
    out=Path("batch-review");out.mkdir(exist_ok=True)
    (out/"comparison.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("ID19_INTEGRATION_VERIFIED "+json.dumps({k:result[k] for k in ("complete_years","before","after","baseline_delta","old_reviewed_top200_slots","new_reviewed_top200_slots","new_feature_top200_slots","rank_only_search_change_years")},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
