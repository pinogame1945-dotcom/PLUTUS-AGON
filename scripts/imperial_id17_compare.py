#!/usr/bin/env python3
"""Compare every ID-0.17.0 year and feature ranking to immutable ID-0.16.0."""
from collections import Counter
import json
from pathlib import Path
from imperial_history_id17 import YEARS, PREFIX, load_year, build
from imperial_id17_policy import ID17_RANK_ONLY, NEW_RANK_ONLY, PROTECTED_REVIEW, extra_display_stop, ORTHOGRAPHY, REVIEW_RUN, HISTORY_TERMS, HISTORY_REPLACED, RESTORE_TERMS, HOLD, CANONICAL_OLD, ID16_TERMS, PRESERVE16, ID17_TERMS, PRESERVE17, REVIEWED17
from imperial_id16_policy import PROTECTED_REVIEW as PARENT_PROTECTED

def read(p):return json.loads(p.read_text(encoding="utf-8"))
def olddir(y):return Path("baseline")/f"imperial-diet-id-0.16.0-year-{y}"
def newdir(y):return Path("batch")/f"{PREFIX}{y}"
def counts(p):return {r[0]:r[1] for r in read(p/"public/words/index.json")}
def top(d):return [v["word"] for v in d["distinctive"]]
def main():
    annual={y:load_year(Path("batch"),y) for y in YEARS}
    import imperial_history_id16 as original
    original.LIMIT=200
    original.build({y:original.load_year(Path("baseline"),y) for y in YEARS},Path("id16-recomputed-200"))
    cross=Path("id17-history")
    index=build(annual,cross)
    oldtot=Counter();newtot=Counter();oldcontrols=Counter();newcontrols=Counter()
    all_y=[];old_flags=Counter();new_flags=Counter();dynamic=set();history_raw=Counter();history_retained=Counter();history_expected=Counter();restored_raw=Counter();restored_retained=Counter();restored_expected=Counter();restored_all_cleaned=Counter();restored16_raw=Counter();restored16_retained=Counter();restored16_expected=Counter();restored16_all=Counter();fuji_context=Counter();restored17_raw=Counter();restored17_retained=Counter();restored17_expected=Counter();restored17_all=Counter();old_flags200=Counter();new_flags200=Counter();search_changes=Counter()
    for y in YEARS:
        p,q=olddir(y),newdir(y)
        a,b=read(p/"year-audit.json"),read(q/"year-audit.json")
        assert a["version"]=="ID-0.16.0" and b["version"]=="ID-0.17.0" and a["year"]==b["year"]==y
        assert a["provenance"]["rules_blob"]=="da942cb60c77355c405196d843c0089b680b6a7b"
        for k in ("source_run","source_artifact","source_manifest_sha256"):
            assert a["provenance"][k]==b["provenance"][k],(y,k)
        assert (a["speech_records"],a["meetings"])==(b["speech_records"],b["meetings"]),(y,"source changed")
        assert b["baseline_tokens"]==a["baseline_tokens"],(y,"denominator changed")
        assert b["analyzed_speeches"]==a["analyzed_speeches"],(y,"analysis volume changed")
        assert a["literal_source_counts"]==b["literal_source_counts"],(y,"literal source counts changed")
        assert a["literal_retained_counts"]==b["literal_retained_counts"],(y,"literal retained counts changed")
        for field in ("history_literal_source_counts","history_literal_retained_counts"):assert a[field]==b[field],(y,field)
        for field in ("id15_literal_source_counts","id15_literal_retained_counts","id15_literal_all_cleaned_counts"):
            assert a[field]==b[field],(y,field,"prior restore changed")
        for field in ("id16_literal_source_counts","id16_literal_retained_counts","id16_literal_all_cleaned_counts","id16_fuji_context"):
            assert a[field]==b[field],(y,field,"prior restore changed")
        assert set(b["id17_literal_source_counts"])==set(ID17_TERMS)
        restored17_raw.update(b["id17_literal_source_counts"]);restored17_retained.update(b["id17_literal_retained_counts"]);restored17_all.update(b["id17_literal_all_cleaned_counts"])
        restored17_expected.update({w:n for w,n in b["id17_literal_source_counts"].items() if n>=20})
        assert all(b["id17_literal_retained_counts"][w]==(n if n>=20 else 0) for w,n in b["id17_literal_source_counts"].items()),y
        assert set(b["id16_literal_source_counts"])==set(ID16_TERMS)
        restored16_raw.update(b["id16_literal_source_counts"]);restored16_retained.update(b["id16_literal_retained_counts"]);restored16_all.update(b["id16_literal_all_cleaned_counts"])
        restored16_expected.update({w:n for w,n in b["id16_literal_source_counts"].items() if n>=20})
        assert all(b["id16_literal_retained_counts"][w]==(n if n>=20 else 0) for w,n in b["id16_literal_source_counts"].items()),y
        fuji_context.update(b["id16_fuji_context"])
        assert b["id16_fuji_context"]["analyzed_total"]-b["id16_fuji_context"]["analyzed_name_removed"]==b["id16_literal_source_counts"]["富士"],y
        assert set(b["id15_literal_source_counts"])==set(RESTORE_TERMS)
        restored_raw.update(b["id15_literal_source_counts"]);restored_retained.update(b["id15_literal_retained_counts"])
        restored_all_cleaned.update(b["id15_literal_all_cleaned_counts"])
        restored_expected.update({w:n for w,n in b["id15_literal_source_counts"].items() if n>=20})
        assert all(b["id15_literal_retained_counts"][w]==(n if n>=20 else 0) for w,n in b["id15_literal_source_counts"].items()),y
        history_raw.update(b["history_literal_source_counts"]);history_retained.update(b["history_literal_retained_counts"])
        history_expected.update({w:n for w,n in b["history_literal_source_counts"].items() if n>=20})
        ix=read(q/"public/index.json"); assert ID17_RANK_ONLY<=set(ix["ranking_excluded_labels"])
        for k in ("top_frequent","top_phrases","top_widespread_members","top_widespread_meetings"):
            assert not any(extra_display_stop(r[1]) for r in ix[k]),(y,k)
        before=read(Path("id16-recomputed-200/years")/f"{y}.json")
        published_before=read(Path("prior-integrated/id16-history/years")/f"{y}.json")
        assert before["distinctive"][:100]==published_before["distinctive"],(y,"parent top100 reconstruction")
        assert len(before["distinctive"])==200,(y,"parent top200")
        after=read(cross/"years"/f"{y}.json")
        assert before["year"]==after["year"]==y and len(before["distinctive"])==200
        for kind in ("distinctive","frequent","rising_yoy","rising_5y","newly_retained","concentrated"):
            assert not any(extra_display_stop(r["word"]) for r in after[kind]),(y,kind)
        assert [(r["word"],r["count"]) for r in after["frequent"][:50]]==[(r[1],r[2]) for r in ix["top_frequent"]],(y,"frequency mismatch")
        bw,aw=counts(p),counts(q)
        for w in REVIEWED17:
            if bw.get(w,0)!=aw.get(w,0):search_changes[w]+=1
        assert not any(bw.get(w,0)!=aw.get(w,0) for w in REVIEWED17),(y,"rank-only counts changed",[(w,bw.get(w,0),aw.get(w,0)) for w in REVIEWED17 if bw.get(w,0)!=aw.get(w,0)])
        assert not {"麦酒","麥酒"} & aw.keys(),(y,"beer alias split")
        assert not (HISTORY_REPLACED-HISTORY_TERMS) & aw.keys(),(y,"historical alias split")
        assert len(after["distinctive"])==200,(y,"incomplete top 100")
        for w in PROTECTED_REVIEW|PARENT_PROTECTED|HOLD|PRESERVE17:oldcontrols[w]+=bw.get(w,0);newcontrols[w]+=aw.get(w,0)
        old_flags200.update(w for w in top(before) if extra_display_stop(w))
        new_flags200.update(w for w in top(after) if extra_display_stop(w))
        flags=[w for w in top(before)[:100] if extra_display_stop(w)]
        remainder=[w for w in top(after)[:100] if extra_display_stop(w)]
        old_flags.update(flags);new_flags.update(remainder);dynamic.update(ix.get("id13_dynamic_excluded_labels",[]))
        for k in ("speech_records","meetings","baseline_tokens","analyzed_speeches","retained_words","blocked_morphemes"):
            oldtot[k]+=a[k];newtot[k]+=b[k]
        newtot["id13_particle_blocks"]+=b.get("id13_particle_blocks",0)
        all_y.append({"year":y,"old_tokens":a["baseline_tokens"],"new_tokens":b["baseline_tokens"],"old_analyzed_speeches":a["analyzed_speeches"],"new_analyzed_speeches":b["analyzed_speeches"],"old_retained":a["retained_words"],"new_retained":b["retained_words"],"old_flagged":flags,"new_flagged":remainder,"particle_blocks":b.get("id13_particle_blocks",0),"old_feature_top100":top(before)[:100],"new_feature_top100":top(after)[:100],"old_feature_top200":top(before),"new_feature_top200":top(after),"id17_source_counts":b["id17_literal_source_counts"],"id17_retained_counts":b["id17_literal_retained_counts"],"historical_source_counts":b["history_literal_source_counts"],"historical_retained_counts":b["history_literal_retained_counts"],"id15_source_counts":b["id15_literal_source_counts"],"id15_retained_counts":b["id15_literal_retained_counts"],"id16_source_counts":b["id16_literal_source_counts"],"id16_retained_counts":b["id16_literal_retained_counts"],"id16_fuji_context":b["id16_fuji_context"]})
    assert oldtot["speech_records"]==newtot["speech_records"]==1747478
    assert oldtot["meetings"]==newtot["meetings"]==26143 and len(all_y)==58
    assert not new_flags
    assert sum(old_flags.values())==9,(old_flags,"unexpected parent top100")
    assert sum(old_flags200.values())==563 and not new_flags200,(old_flags200,new_flags200)
    assert restored17_retained==restored17_expected and all(restored17_raw[w]>0 for w in ID17_TERMS),(restored17_raw,restored17_retained,restored17_expected)
    assert all(history_raw[w]>0 for w in HISTORY_TERMS) and history_retained==history_expected,("restored source/count reconciliation",history_raw,history_retained,history_expected)
    assert restored_retained==restored_expected,("ID15 restored counts",restored_retained,restored_expected)
    assert all(restored_raw[w]>0 for w in ("樟脳","露探","星亨","加藤友三郎","商品券","シベリア","チェコ","富田幸次郎")),restored_raw
    assert restored16_retained==restored16_expected,("ID16 restored counts",restored16_retained,restored16_expected)
    assert all(restored16_raw[w]>0 for w in ID16_TERMS),restored16_raw
    assert fuji_context["analyzed_name_removed"]>0 and fuji_context["analyzed_total"]-fuji_context["analyzed_name_removed"]==restored16_raw["富士"],fuji_context
    controls={w:{"before":oldcontrols[w],"after":newcontrols[w],"delta":newcontrols[w]-oldcontrols[w]} for w in sorted(PROTECTED_REVIEW|PARENT_PROTECTED|HOLD|PRESERVE17)}
    # Do not silently erase genuine vocabulary; review any large protected-word losses.
    severe={w:r for w,r in controls.items() if w in PARENT_PROTECTED and w not in CANONICAL_OLD and w!="富士" and r["before"]>=100 and r["after"]<r["before"]*.5}
    assert not severe,("Severe protected vocabulary regression",severe)
    assert newcontrols["ビール"]>=oldcontrols["ビール"]*.9,("Beer restoration under 90%",controls["ビール"])
    result={"period":[1890,1947],"versions":["ID-0.16.0","ID-0.17.0"],"complete_years":58,"source_review_run":REVIEW_RUN,"history_literal_raw":dict(history_raw),"history_literal_retained":dict(history_retained),"id15_restored_raw":dict(restored_raw),"id15_restored_retained":dict(restored_retained),"id15_restored_all_cleaned":dict(restored_all_cleaned),"id17_restored_raw":dict(restored17_raw),"id17_restored_retained":dict(restored17_retained),"id17_restored_all_cleaned":dict(restored17_all),"old_flagged_top200_slots":sum(old_flags200.values()),"new_flagged_top200_slots":sum(new_flags200.values()),"old_flagged_top200_words":dict(old_flags200),"rank_only_search_changes":dict(search_changes),"id16_restored_raw":dict(restored16_raw),"id16_restored_retained":dict(restored16_retained),"id16_restored_all_cleaned":dict(restored16_all),"fuji_context":dict(fuji_context),"judgment_hold":sorted(HOLD),"new_static_exclusions":sorted(NEW_RANK_ONLY),"before":dict(oldtot),"after":dict(newtot),"baseline_delta":newtot["baseline_tokens"]-oldtot["baseline_tokens"],"baseline_delta_percent":100*(newtot["baseline_tokens"]/oldtot["baseline_tokens"]-1),"old_flagged_feature_slots":sum(old_flags.values()),"new_flagged_feature_slots":sum(new_flags.values()),"old_flagged_words":dict(old_flags),"dynamic_excluded_labels":sorted(dynamic),"fixed_rank_only_labels":sorted(ID17_RANK_ONLY),"glyph_map":ORTHOGRAPHY,"controls":controls,"years":all_y,"note":"Rule matches are not a measured error rate; remaining unfamiliar terms require editorial inspection. No Pages publication."}
    out=Path("batch-review");out.mkdir(exist_ok=True)
    (out/"comparison.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("ID17_INTEGRATION_VERIFIED "+json.dumps({k:result[k] for k in ["complete_years","before","after","baseline_delta","baseline_delta_percent","old_flagged_feature_slots","new_flagged_feature_slots"]}|{"dynamic_excluded_count":len(dynamic),"static_excluded_count":len(ID17_RANK_ONLY)},ensure_ascii=False),flush=True)
    for row in all_y:
        print("ID17_YEAR "+json.dumps({k:row[k] for k in ("year","old_tokens","new_tokens","old_flagged","particle_blocks")}|{"old_top10":row["old_feature_top100"][:10],"new_top10":row["new_feature_top100"][:10]},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
