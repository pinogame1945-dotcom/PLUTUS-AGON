#!/usr/bin/env python3
"""ID20 same-source comparison: frozen prior oracles, scoped display, and separately verified new counts."""
from collections import Counter
from pathlib import Path
import json
from imperial_history_id20 import YEARS,PREFIX,load_year,build
from imperial_history_id19 import load_year as load_parent
from imperial_id19_compare import PRIOR_FIELDS as BASE_FIELDS
from imperial_id20_policy import (BASE19_BLOB,ID20_RANK_ONLY,REVIEWED20,SCOPED20,ID20_TERMS,FULL20,
    PROTECTED_REVIEW,PRESERVE20,BOUNDARY20,SUPERSEDED15,scoped_rank_only,extra_display_stop,global_extra_display_stop,AUDIT_SHA256,REVIEW_RUN)
from imperial_id19_policy import PROTECTED_REVIEW as PARENT_PROTECTED
PRIOR_FIELDS=BASE_FIELDS+("id19_literal_source_counts","id19_literal_retained_counts","id19_literal_all_cleaned_counts",
                         "id19_context_removed","id19_context_removed_all_clean","id19_boundary_removed")
def read(p):return json.loads(p.read_text(encoding="utf-8"))
def counts(p):return {r[0]:r[1] for r in read(p/"public/words/index.json")}
def top(p):return [v["word"] for v in p["distinctive"]]
def compare_year(y,p,q):
    a,b=read(p/"year-audit.json"),read(q/"year-audit.json")
    assert a["year"]==b["year"]==y and a["version"]=="ID-0.19.0" and b["version"]=="ID-0.20.0"
    assert a["provenance"]["rules_blob"]==BASE19_BLOB
    assert b["provenance"]["previous_rules_blob"]==BASE19_BLOB
    assert b["provenance"]["feature_review_audit_sha256"]==AUDIT_SHA256
    for k in ("source_run","source_artifact","source_manifest_sha256"):assert a["provenance"][k]==b["provenance"][k],(y,k)
    for k in PRIOR_FIELDS:assert a[k]==b[k],(y,k,"prior immutable")
    exact=b["id20_literal_source_counts"];retained=b["id20_literal_retained_counts"]
    assert set(exact)==set(retained)==ID20_TERMS
    assert all(retained[w]==(n if n>=20 else 0) for w,n in exact.items()),(y,"ID20 retained")
    assert b["id20_id15_superseded_labels"]==sorted(SUPERSEDED15)
    assert all(exact[w]>=a["id15_literal_source_counts"][w] for w in SUPERSEDED15)
    assert all(n<=b["id20_boundary_source_capacity"].get(w,0) for w,n in b["id20_boundary_removed"].items())
    ix=read(q/"public/index.json")
    assert ID20_RANK_ONLY|scoped_rank_only(y)<=set(ix["ranking_excluded_labels"])
    assert b["id20_scoped_rank_excluded_labels"]==sorted(scoped_rank_only(y))
    for k in ("top_frequent","top_phrases","top_widespread_members","top_widespread_meetings"):
        assert not any(extra_display_stop(r[1],y) for r in ix[k]),(y,k)
    bw,aw=counts(p),counts(q)
    assert not {"麦酒","麥酒"} & aw.keys()
    assert all(aw.get(w,0)==retained[w] for w in ID20_TERMS)
    # Display-only suppression must not mutate a source/search count. Overlay
    # and narrow morpheme corrections can independently change candidate counts:
    # record all changes rather than masking them.
    diffs={w:[bw.get(w,0),aw.get(w,0)] for w in REVIEWED20|scoped_rank_only(y) if bw.get(w,0)!=aw.get(w,0)}
    return a,b,bw,aw,diffs,ix
def main():
    annual={y:load_year(Path("batch"),y) for y in YEARS}
    cross=Path("id20-history");index=build(annual,cross)
    assert index["ranking_excluded_by_year"]=={str(y):sorted(v) for y,v in SCOPED20.items()}
    rows=[];old_exact=Counter();new_exact=Counter();old_scoped=Counter();new_scoped=Counter()
    oldtot=Counter();newtot=Counter();raw=Counter();kept=Counter();raw_all=Counter();removed=Counter();boundary=Counter();boundary_years={}
    controls0=Counter();controls1=Counter();diffs_total=Counter();new_top=Counter()
    for y in YEARS:
        p=Path("baseline")/f"imperial-diet-id-0.19.0-year-{y}";q=Path("batch")/f"{PREFIX}{y}"
        load_parent(Path("baseline"),y)
        a,b,bw,aw,diffs,ix=compare_year(y,p,q)
        before=read(Path("prior-integrated/id19-history/years")/f"{y}.json")
        after=read(cross/"years"/f"{y}.json")
        old,new=top(before),top(after)
        assert len(old)==len(new)==200 and before["year"]==after["year"]==y
        for kind in ("distinctive","frequent","rising_yoy","rising_5y","newly_retained","concentrated"):
            assert not any(extra_display_stop(r["word"],y) for r in after[kind]),(y,kind)
        assert [(r["word"],r["count"]) for r in after["frequent"][:50]]==[(r[1],r[2]) for r in ix["top_frequent"]],(y,"frequency mismatch")
        oe=[w for w in old if w in REVIEWED20];ne=[w for w in new if w in REVIEWED20]
        os=[w for w in old if w in scoped_rank_only(y)];ns=[w for w in new if w in scoped_rank_only(y)]
        old_exact.update(oe);new_exact.update(ne);old_scoped.update(os);new_scoped.update(ns)
        assert set(os)==scoped_rank_only(y),(y,"scoped labels not in audited previous top200",os,scoped_rank_only(y))
        new_top.update(set(new)-set(old));diffs_total.update(diffs.keys())
        raw.update(b["id20_literal_source_counts"]);raw_all.update(b["id20_literal_all_cleaned_counts"]);kept.update(b["id20_literal_retained_counts"]);removed.update(b["id20_context_removed"])
        boundary.update(b["id20_boundary_removed"]);boundary_years[str(y)]=b["id20_boundary_removed"]
        for w in PROTECTED_REVIEW|PRESERVE20:
            controls0[w]+=bw.get(w,0);controls1[w]+=aw.get(w,0)
        for k in ("speech_records","meetings","baseline_tokens","analyzed_speeches","retained_words"):
            oldtot[k]+=a[k];newtot[k]+=b[k]
        rows.append({"year":y,"old_feature_top100":old[:100],"new_feature_top100":new[:100],"old_feature_top200":old,"new_feature_top200":new,
            "new_entries":[w for w in new if w not in old],"old_exact_flags":oe,"old_scoped_flags":os,
            "search_differences":diffs,"id20_literal_source_counts":b["id20_literal_source_counts"],
            "id20_literal_retained_counts":b["id20_literal_retained_counts"],"id20_context_removed":b["id20_context_removed"],
            "id20_boundary_removed":b["id20_boundary_removed"]})
    assert len(rows)==58 and oldtot["speech_records"]==newtot["speech_records"]==1747478
    assert oldtot["meetings"]==newtot["meetings"]==26143
    assert oldtot["baseline_tokens"]==newtot["baseline_tokens"]==120401642
    assert oldtot["analyzed_speeches"]==newtot["analyzed_speeches"]==1664328
    assert sum(old_exact.values())==11 and sum(old_scoped.values())==69 and not new_exact and not new_scoped,(old_exact,old_scoped,new_exact,new_scoped)
    severe={w:[controls0[w],controls1[w]] for w in PARENT_PROTECTED if w not in ID20_TERMS|BOUNDARY20 and controls0[w]>=100 and controls1[w]<.5*controls0[w]}
    assert not severe,("protected vocabulary regression",severe)
    result={"period":[1890,1947],"versions":["ID-0.19.0","ID-0.20.0"],"complete_years":58,"source_review_run":REVIEW_RUN,"audit_sha256":AUDIT_SHA256,
      "before":dict(oldtot),"after":dict(newtot),"baseline_delta":0,"old_flagged_top200_slots":sum(old_exact.values())+sum(old_scoped.values()),
      "new_flagged_top200_slots":sum(new_exact.values())+sum(new_scoped.values()),"old_exact_top200_slots":sum(old_exact.values()),
      "old_scoped_top200_slots":sum(old_scoped.values()),"new_static_exclusions":sorted(REVIEWED20),"year_scoped_exclusions":index["ranking_excluded_by_year"],
      "rank_only_search_change_years":dict(diffs_total),"id20_restored_raw":dict(raw),"id20_restored_retained":dict(kept),
      "id20_restored_all_cleaned":dict(raw_all),"id20_context_removed":dict(removed),"id20_boundary_removed":dict(boundary),"id20_boundary_by_year":boundary_years,
      "full_terms":sorted(FULL20),"new_feature_top200_slots":sum(new_top.values()),"new_feature_top200_words":dict(new_top),
      "controls":{w:{"before":controls0[w],"after":controls1[w]} for w in sorted(PROTECTED_REVIEW|PRESERVE20)},"years":rows,
      "note":"Global exact + scoped year rank-only exclusions; 10 source terms; prior Siberia oracle baseline separately verified and expanded; no Pages publication."}
    out=Path("batch-review");out.mkdir(exist_ok=True)
    (out/"comparison.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("ID20_INTEGRATION_VERIFIED "+json.dumps({k:result[k] for k in ("complete_years","before","after","baseline_delta","old_flagged_top200_slots","new_flagged_top200_slots","new_feature_top200_slots","rank_only_search_change_years")},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
