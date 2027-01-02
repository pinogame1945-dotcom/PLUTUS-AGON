#!/usr/bin/env python3
"""Apply integrated ID-0.21.0 per calendar year; preserve prior baselines."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import imperial_id21_policy as engine

VERSION="ID-0.21.0"
ENGINE_BLOB="fa485c4ab7448b2bd07140dc7cbb7b28a9919ddb"
ID5_BLOB="7a1a906df447fed1f54fd2b2fe73586a650cffe9"
ID6_BLOB="897d23a766eabe4e1d3a208b4ebba593dbdbacf6"
ID7_BLOB="d23454994ccc5da851bcc5786f824a0f85b9e4f6"
ID8_BLOB="8997538a57fe20ecc550c25ef691e2887d5261bb"
ID9_BLOB="6032002d41b54cb4459860c506ed4bcb119f8fa4"
ID10_BLOB="2f359adf95ba105902111c0226979802428b8c17"
ID11_BLOB="3f74384f49421b47fdcf25a2c3d2980f477613fb"
ID12_BLOB="3bab0ed9085a300486d999d81aa7e6b280e8453c"

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def git_blob_hash(path):
    b=path.read_bytes()
    return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()

def overview(rows):
    return [{"rank":i+1,"word":r[1],"count":r[2],"members":r[3],"caucuses":r[4],"meetings":r[5]}
            for i,r in enumerate(rows[:50])]

def source_examples(public,index,rows):
    result={}
    for item in rows[:30]:
        wid,word=item[:2]
        shard=read(public/"words"/("%04d.json"%(wid//index["word_shard"])))
        refs=shard["rows"][wid%index["word_shard"]][-1]
        items=[]
        for source_id,count in refs[:2]:
            ref=shard["sources"][source_id]
            issue,order=ref[0].rsplit("_",1)
            items.append({"speech_id":ref[0],"date":ref[1],"speaker":ref[2],
                          "url":ref[3] or "https://teikokugikai-i.ndl.go.jp/txt/"+issue+"/"+str(int(order)),
                          "occurrences":count})
        result[word]=items
    return result

def verify_literal_source(raw,year):
    # Independent raw-spelling oracle; unlike the production overlay it
    # does not use literal_counts or normalized text.
    from imperial_archive_collect import date_window
    from trends_archive import load_month
    from trends_core import clean_speech,month_ranges
    patterns={
        "大東亜":r"大東[亞亜]",
        "大東亜戦争":r"大東[亞亜][戰戦][爭争]",
        "大東亜共栄圏":r"大東[亞亜]共[榮栄][圈圏]",
        "大東亜省":r"大東[亞亜]省",
    }
    history_patterns={"欧州":r"(?:[歐欧]羅巴|[歐欧][洲州]|ヨーロッパ)", "博覧会":r"博[覽覧][會会]", "展覧会":r"展[覽覧][會会]"}
    compiled={w:re.compile(p) for w,p in (patterns|history_patterns).items()}
    result=Counter({w:0 for w in compiled})
    first,last=date_window(year)
    for a,b in month_ranges(first,last):
        for meeting in load_month(raw,a,b):
            if meeting.get("imageKind")!="会議録":continue
            for speech in meeting.get("speechRecord") or []:
                body,reason=clean_speech(speech)
                if reason:continue
                for w,p in compiled.items():result[w]+=len(p.findall(body))
    return {w:result[w] for w in patterns},{w:result[w] for w in history_patterns}

def one(year,raw,out,code,raw_run,raw_artifact):
    sys.path.insert(0,str(code))
    os.environ["IMPERIAL_RESEARCH_VERSION"]=VERSION
    os.environ["IMPERIAL_RESEARCH_YEAR"]=str(year)
    from imperial_archive_collect import verify_existing,date_window
    import benchmark_trends_metrics as bench
    from trends_normalize import ANALYSIS_REVISION
    assert ANALYSIS_REVISION==VERSION
    manifest=verify_existing(raw,year)
    first,last=date_window(year)
    excluded=Counter();source_counts=Counter();source_all_clean=Counter();source16_counts=Counter();source16_all_clean=Counter();fuji=Counter();source17_counts=Counter();source17_all_clean=Counter();source18_counts=Counter();source18_all_clean=Counter();context18=Counter();context18_all=Counter();source19_counts=Counter();source19_all_clean=Counter();context19=Counter();context19_all=Counter();boundary_capacity=Counter();source20_counts=Counter();source20_all_clean=Counter();context20=Counter();context20_all=Counter();boundary20_capacity=Counter();source21_counts=Counter();source21_all_clean=Counter();original=bench.prepare_meeting
    from trends_core import clean_speech
    def audited(meeting,tokenizer):
        row=original(meeting,tokenizer)
        excluded.update(row["excluded"])
        # Independently count exact source forms, once per eligible analyzed
        # speech, and record cleaned but non-analyzed occurrences separately.
        if meeting.get("imageKind")=="会議録":
            source_by_id={str(s["speechID"]):s for s in meeting.get("speechRecord",[])}
            analyzed={s["speechID"]:s for s in row["speeches"]}
            for sid,source in source_by_id.items():
                body,reason=clean_speech(source)
                if reason:continue
                expected=engine.oracle_counts(body)
                source_all_clean.update(expected)
                expected16,total16,removed16=engine.oracle16(body)
                source16_all_clean.update(expected16)
                expected17=engine.oracle17(body)
                source17_all_clean.update(expected17)
                expected18,removed18=engine.oracle18(body)
                source18_all_clean.update(expected18);context18_all.update(removed18)
                expected19,removed19=engine.oracle19(body)
                source19_all_clean.update(expected19);context19_all.update(removed19)
                expected20,removed20=engine.oracle20(body)
                source20_all_clean.update(expected20);context20_all.update(removed20)
                expected21=engine.oracle21(body)
                source21_all_clean.update(expected21)
                fuji["all_clean_total"]+=total16
                fuji["all_clean_name_removed"]+=removed16
                if sid not in analyzed:continue
                actual={w:n for w,n in analyzed[sid]["terms"].items() if w in engine.RESTORE_TERMS}
                assert {w:n for w,n in actual.items() if w not in engine.SUPERSEDED15}=={w:n for w,n in expected.items() if w not in engine.SUPERSEDED15},(year,sid,actual,dict(expected))
                source_counts.update(expected)
                actual16={w:n for w,n in analyzed[sid]["terms"].items() if w in engine.ID16_TERMS}
                assert actual16==dict(expected16),(year,sid,"ID16 literal/context",actual16,dict(expected16))
                source16_counts.update(expected16)
                actual17={w:n for w,n in analyzed[sid]["terms"].items() if w in engine.ID17_TERMS}
                assert actual17==dict(expected17),(year,sid,"ID17 exact source",actual17,dict(expected17))
                source17_counts.update(expected17)
                actual18={w:n for w,n in analyzed[sid]["terms"].items() if w in engine.ID18_TERMS}
                assert actual18==dict(expected18),(year,sid,"ID18 literal and context",actual18,dict(expected18))
                source18_counts.update(expected18);context18.update(removed18)
                actual19={w:n for w,n in analyzed[sid]["terms"].items() if w in engine.ID19_TERMS}
                assert actual19==dict(expected19),(year,sid,"ID19 complete term/context",actual19,dict(expected19))
                source19_counts.update(expected19);context19.update(removed19)
                actual20={w:n for w,n in analyzed[sid]["terms"].items() if w in engine.ID20_TERMS}
                assert actual20==dict(expected20),(year,sid,"ID20 full term",actual20,dict(expected20))
                source20_counts.update(expected20);context20.update(removed20)
                actual21={w:n for w,n in analyzed[sid]["terms"].items() if w in engine.ID21_TERMS}
                assert actual21==dict(expected21),(year,sid,"ID21 exact full term",actual21,dict(expected21))
                source21_counts.update(expected21)
                boundary20_capacity.update(engine.boundary_capacity20(body))
                # Source upper bound independently computed without tokenizer.
                boundary_capacity.update({
                    "雲丹":len(re.findall(r"[ヤヨやよ][ \t]*\r?\n[ \t]*[ウう][ニに]",body)),
                    "ニーナ":len(re.findall(r"(?:ニナ|にな)[ \t]*\r?\n[ \t]*[ルリラレッツるりられっつ]",body)),
                    "おた":len(re.findall(r"[変變売賣分貰残殘]ヲタ",body)),
                    "災い":len(re.findall(r"震[ \t]*\r?\n[ \t]*災",body)),
                })
                fuji["analyzed_total"]+=total16
                fuji["analyzed_name_removed"]+=removed16
        return row
    bench.prepare_meeting=audited
    with tempfile.TemporaryDirectory(prefix="imperial-id-batch-") as work:
        bench.run(first,last,Path(work),out,raw_archive=raw,source_snapshot=manifest)
    report=read(out/"summary.json");public=out/"public";index=read(public/"index.json")
    assert index["analysis_revision"]==report["normalization"]["version"]==VERSION
    assert report["source_mode"]=="archive" and report["api_requests"]==0
    assert (report["meetings"],report["speech_records"])==(manifest["meetings"],manifest["speech_records"])
    assert report["analyzed_speeches"]+sum(excluded.values())==manifest["speech_records"]
    # Only aggregate output and source references are retained.
    words=read(public/"words/index.json")
    raw_literal,history_literal=verify_literal_source(raw,year)
    from trends_metrics import MIN_TERM_COUNT
    actual={r[0]:r[1] for r in words}
    diag=report["normalization"]["diagnostics"]
    assert not {"麦酒","麥酒"} & actual.keys(),(year,"beer alias split")
    for w,n in raw_literal.items():
        assert diag.get("id12_literal:"+w,0)==n,(year,w,"direct literal count",diag.get("id12_literal:"+w,0),n)
        assert actual.get(w,0)==(n if n>=MIN_TERM_COUNT else 0),(year,w,"retained literal count",actual.get(w,0),n)
    assert not (engine.REPLACED_LABELS-engine.LITERAL_TERMS) & actual.keys()
    for w,n in history_literal.items():
        assert diag.get("id14_literal:"+w,0)==n,(year,w,"historical source count",diag.get("id14_literal:"+w,0),n)
        assert actual.get(w,0)==(n if n>=MIN_TERM_COUNT else 0),(year,w,"historical retained count",actual.get(w,0),n)
    assert not (engine.HISTORY_REPLACED-engine.HISTORY_TERMS) & actual.keys(),(year,"historical alias split")
    restored={w:source_counts[w] for w in sorted(engine.RESTORE_TERMS)}
    restored_all={w:source_all_clean[w] for w in sorted(engine.RESTORE_TERMS)}
    for w,n in restored.items():
        assert diag.get("id15_literal:"+w,0)==n,(year,w,"raw source count",diag.get("id15_literal:"+w,0),n)
        if w not in engine.SUPERSEDED15:
            assert actual.get(w,0)==(n if n>=MIN_TERM_COUNT else 0),(year,w,"retained restored count",actual.get(w,0),n)
    restored16={w:source16_counts[w] for w in sorted(engine.ID16_TERMS)}
    restored16_all={w:source16_all_clean[w] for w in sorted(engine.ID16_TERMS)}
    for w,n in restored16.items():
        assert diag.get("id16_literal:"+w,0)==n,(year,w,"ID16 exact source count",diag.get("id16_literal:"+w,0),n)
        assert actual.get(w,0)==(n if n>=MIN_TERM_COUNT else 0),(year,w,"ID16 retained restored count",actual.get(w,0),n)
    assert fuji["analyzed_total"]-fuji["analyzed_name_removed"]==restored16["富士"],(year,fuji,restored16)
    assert fuji["all_clean_total"]-fuji["all_clean_name_removed"]==restored16_all["富士"],(year,fuji,restored16_all)
    assert diag.get("id16_fuji_raw_total",0)==fuji["analyzed_total"],(year,fuji,diag)
    assert diag.get("id16_fuji_name_fragment_removed",0)==fuji["analyzed_name_removed"],(year,fuji,diag)
    restored17={w:source17_counts[w] for w in sorted(engine.ID17_TERMS)}
    restored17_all={w:source17_all_clean[w] for w in sorted(engine.ID17_TERMS)}
    for w,n in restored17.items():
        assert diag.get("id17_literal:"+w,0)==n,(year,w,"ID17 exact source count",diag.get("id17_literal:"+w,0),n)
        assert actual.get(w,0)==(n if n>=MIN_TERM_COUNT else 0),(year,w,"ID17 retained restored count",actual.get(w,0),n)
    restored18={w:source18_counts[w] for w in sorted(engine.ID18_TERMS)}
    restored18_all={w:source18_all_clean[w] for w in sorted(engine.ID18_TERMS)}
    for w,n in restored18.items():
        assert diag.get("id18_literal:"+w,0)==n,(year,w,"ID18 exact source count",diag.get("id18_literal:"+w,0),n)
        assert diag.get("id18_context_removed:"+w,0)==context18[w],(year,w,"ID18 contextual oracle")
        assert actual.get(w,0)==(n if n>=MIN_TERM_COUNT else 0),(year,w,"ID18 retained restored count",actual.get(w,0),n)
    restored19={w:source19_counts[w] for w in sorted(engine.ID19_TERMS)}
    restored19_all={w:source19_all_clean[w] for w in sorted(engine.ID19_TERMS)}
    boundary19={w:diag.get("id19_boundary_removed:"+w,0) for w in sorted(engine.BOUNDARY19)}
    assert all(n<=boundary_capacity[w] for w,n in boundary19.items()),(year,boundary19,boundary_capacity)
    for w,n in restored19.items():
        assert diag.get("id19_literal:"+w,0)==n,(year,w,"ID19 exact source count",diag.get("id19_literal:"+w,0),n)
        assert diag.get("id19_context_removed:"+w,0)==context19[w],(year,w,"ID19 contextual oracle")
        assert actual.get(w,0)==(n if n>=MIN_TERM_COUNT else 0),(year,w,"ID19 retained restored count",actual.get(w,0),n)
    restored20={w:source20_counts[w] for w in sorted(engine.ID20_TERMS)}
    restored20_all={w:source20_all_clean[w] for w in sorted(engine.ID20_TERMS)}
    boundary20={w:diag.get("id20_boundary_removed:"+w,0) for w in sorted(engine.BOUNDARY20)}
    assert all(n<=boundary20_capacity[w] for w,n in boundary20.items()),(year,boundary20,boundary20_capacity)
    assert restored20["シベリア"]>=restored["シベリア"] and restored20_all["シベリア"]>=restored_all["シベリア"],(year,restored20,restored)
    for w,n in restored20.items():
        assert diag.get("id20_literal:"+w,0)==n,(year,w,"ID20 source count")
        assert actual.get(w,0)==(n if n>=MIN_TERM_COUNT else 0),(year,w,"ID20 retained source count",actual.get(w,0),n)
        assert diag.get("id20_context_removed:"+w,0)==context20[w],(year,w,"ID20 context")
    restored21={w:source21_counts[w] for w in sorted(engine.ID21_TERMS)}
    restored21_all={w:source21_all_clean[w] for w in sorted(engine.ID21_TERMS)}
    for w,n in restored21.items():
        assert diag.get("id21_literal:"+w,0)==n,(year,w,"ID21 literal count")
        assert actual.get(w,0)==(n if n>=MIN_TERM_COUNT else 0),(year,w,"ID21 retained count",actual.get(w,0),n)
    report["normalization"]["id21_literal_rescue"]={"source_verified":True,"counts_on_cleaned_analyzed_speeches":restored21,"counts_on_all_cleaned_speeches":restored21_all,"threshold":MIN_TERM_COUNT,"method":"independent raw-glyph regex oracle; exact replacement, not additive; frozen prior name series"}
    report["normalization"]["id20_literal_rescue"]={"source_verified":True,"counts_on_cleaned_analyzed_speeches":restored20,"counts_on_all_cleaned_speeches":restored20_all,"context_removed":dict(context20),"context_removed_all_clean":dict(context20_all),"boundary_morphemes_blocked":boundary20,"threshold":MIN_TERM_COUNT,"id15_superseded_labels":sorted(engine.SUPERSEDED15),"id15_baseline_source_counts_unchanged":True,"method":"exact source spans; independent per-speech oracle, scoped rank exclusions, distinct boundary diagnostic; no duplicate law suffix counts"}
    report["normalization"]["id19_literal_rescue"]={"source_verified":True,"counts_on_cleaned_analyzed_speeches":restored19,"counts_on_all_cleaned_speeches":restored19_all,"context_removed":dict(context19),"context_removed_all_clean":dict(context19_all),"boundary_morphemes_blocked":boundary19,"threshold":MIN_TERM_COUNT,"method":"exact attested source forms incl. single physical newline, independently verified against regex spans; actual morpheme surface + original boundary required for OCR/line-break blocks"}
    report["normalization"]["id18_literal_rescue"]={"source_verified":True,"counts_on_cleaned_analyzed_speeches":restored18,"counts_on_all_cleaned_speeches":restored18_all,"context_removed":dict(context18),"context_removed_all_clean":dict(context18_all),"threshold":MIN_TERM_COUNT,"method":"exact canonical source count with independent regex span oracle; only attested full-name/compound spans subtracted"}
    report["normalization"]["id17_literal_rescue"]={"source_verified":True,"counts_on_cleaned_analyzed_speeches":restored17,"counts_on_all_cleaned_speeches":restored17_all,"threshold":MIN_TERM_COUNT,"method":"independent regex oracle, per-speech equality and exact replacement"}
    report["normalization"]["id16_literal_rescue"]={"source_verified":True,"counts_on_cleaned_analyzed_speeches":restored16,"counts_on_all_cleaned_speeches":restored16_all,"fuji_context":dict(fuji),"threshold":MIN_TERM_COUNT,"method":"independent per-source regex/span oracle, per-speech equality, canonical replacement; Fuji only outside confirmed personal names"}
    report["normalization"]["id15_literal_rescue"]={"source_verified":True,"counts_on_cleaned_analyzed_speeches":restored,"counts_on_all_cleaned_speeches":restored_all,"threshold":MIN_TERM_COUNT,"method":"independent per-source regex oracle, per-speech equality, canonical replacement, source variants are search-only"}
    report["normalization"]["history_literal_rescue"]={"source_verified":True,"per_label_counts":history_literal,"labels":sorted(engine.HISTORY_TERMS),"threshold":MIN_TERM_COUNT,"method":"exact raw spelling oracle; replacement, no duplicate count per label"}
    report["normalization"]["literal_rescue"]={"source_verified":True,"per_label_counts":raw_literal,"labels":sorted(engine.LITERAL_TERMS),"threshold":MIN_TERM_COUNT,"method":"exact source-spelling count replaces prior per-speech candidates; overlapping different labels permitted; baseline unchanged"}
    blocked_by_label=Counter()
    for (label,surface,pos),count in engine.BLOCKED.items():blocked_by_label[label]+=count
    provenance={"series":"ID","version":VERSION,"base_rules_blob":ENGINE_BLOB, "previous_rules_blob":engine.BASE20_BLOB, "id19_rules_blob":engine.BASE19_BLOB, "id18_rules_blob":engine.BASE18_BLOB, "id17_rules_blob":engine.BASE17_BLOB, "id16_rules_blob":engine.BASE16_BLOB, "id15_rules_blob":engine.BASE15_BLOB, "id14_rules_blob":engine.BASE14_BLOB, "id131_rules_blob":engine.BASE131_BLOB, "id13_rules_blob":engine.BASE13_BLOB, "id12_rules_blob":ID12_BLOB, "id11_rules_blob":ID11_BLOB, "feature_review_snapshot":engine.RANK_REVIEW_SNAPSHOT, "feature_review_run":engine.REVIEW_RUN, "feature_review_audit_sha256":engine.AUDIT_SHA256, "id10_rules_blob":ID10_BLOB, "id9_rules_blob":ID9_BLOB, "id8_rules_blob":ID8_BLOB, "id7_rules_blob":ID7_BLOB, "id6_rules_blob":ID6_BLOB, "id5_rules_blob":ID5_BLOB, "rules_blob":git_blob_hash(Path(engine.__file__)), "context_audit_run":engine.CONTEXT_AUDIT_RUN,
                "workflow_commit":os.environ.get("GITHUB_SHA"),"source_run":raw_run,
                "source_artifact":raw_artifact,"source_manifest_sha256":hashlib.sha256((raw/"manifest.json").read_bytes()).hexdigest()}
    report["research"]=provenance
    engine.write_json(out/"summary.json",report)
    audit={"year":year,"version":VERSION,"meetings":manifest["meetings"],"speech_records":manifest["speech_records"],
           "raw_gzip_bytes":manifest["raw_gzip_bytes"],"analyzed_speeches":report["analyzed_speeches"],
           "excluded":dict(excluded),"baseline_tokens":report["baseline_tokens"],"retained_words":index["word_count"],
           "blocked_morphemes":sum(engine.BLOCKED.values()),"blocked_by_label":dict(blocked_by_label),
           "blocked_forms":engine.serialize_counter(engine.BLOCKED),"observed_forms":engine.serialize_counter(engine.OBSERVED),
           "top_frequent":overview(index["top_frequent"]),"top_phrases":overview(index["top_phrases"]),
           "top_widespread":overview(index["top_widespread_meetings"]),
           "top_sources":source_examples(public,index,index["top_frequent"]),
           "phrase_sources":source_examples(public,index,index["top_phrases"]),
           "search_watch":{r[0]:r[1] for r in words if r[0] in engine.SEARCH_WATCH},
           "monthly":manifest["months"],"diagnostics":report["normalization"]["diagnostics"],"provenance":provenance}
    assert not (engine.ID3_RANK_ONLY|engine.ID4_RANK_ONLY|engine.ID5_RANK_ONLY|engine.ID6_RANK_ONLY|engine.ID7_RANK_ONLY|engine.ID8_RANK_ONLY|engine.ID9_RANK_ONLY|engine.ID10_RANK_ONLY|engine.ID11_RANK_ONLY|engine.ID12_RANK_ONLY|engine.ID21_RANK_ONLY)&{r["word"] for r in audit["top_frequent"]+audit["top_phrases"]}
    assert (engine.ID8_RANK_ONLY|engine.ID9_RANK_ONLY|engine.ID10_RANK_ONLY|engine.ID11_RANK_ONLY|engine.ID12_RANK_ONLY|engine.ID21_RANK_ONLY) <= set(index["ranking_excluded_labels"])
    for key in ("top_frequent","top_phrases","top_widespread_members","top_widespread_meetings"):
        assert not (engine.ID8_RANK_ONLY|engine.ID9_RANK_ONLY|engine.ID10_RANK_ONLY|engine.ID11_RANK_ONLY|engine.ID12_RANK_ONLY|engine.ID21_RANK_ONLY) & {r[1] for r in index[key]}
    assert engine.scoped_rank_only(year)<=set(index["ranking_excluded_labels"])
    audit["id20_scoped_rank_excluded_labels"]=sorted(engine.base20.scoped_rank_only(year))
    audit["id21_scoped_rank_excluded_labels"]=sorted(engine.scoped_rank_only(year))
    audit["id21_literal_source_counts"]=restored21
    audit["id21_literal_all_cleaned_counts"]=restored21_all
    audit["id21_literal_retained_counts"]={w:actual.get(w,0) for w in restored21}
    audit["id20_literal_source_counts"]=restored20
    audit["id20_literal_all_cleaned_counts"]=restored20_all
    audit["id20_literal_retained_counts"]={w:actual.get(w,0) for w in restored20}
    audit["id20_context_removed"]=dict(context20)
    audit["id20_context_removed_all_clean"]=dict(context20_all)
    audit["id20_boundary_removed"]=boundary20
    audit["id20_boundary_source_capacity"]=dict(boundary20_capacity)
    audit["id20_id15_superseded_labels"]=sorted(engine.SUPERSEDED15)
    audit["id19_literal_source_counts"]=restored19
    audit["id19_literal_all_cleaned_counts"]=restored19_all
    audit["id19_literal_retained_counts"]={w:actual.get(w,0) for w in restored19}
    audit["id19_context_removed"]=dict(context19)
    audit["id19_context_removed_all_clean"]=dict(context19_all)
    audit["id19_boundary_removed"]=boundary19
    audit["id19_boundary_source_capacity"]=dict(boundary_capacity)
    audit["id18_literal_source_counts"]=restored18
    audit["id18_literal_all_cleaned_counts"]=restored18_all
    audit["id18_literal_retained_counts"]={w:actual.get(w,0) for w in restored18}
    audit["id18_context_removed"]=dict(context18)
    audit["id18_context_removed_all_clean"]=dict(context18_all)
    audit["id17_literal_source_counts"]=restored17
    audit["id17_literal_all_cleaned_counts"]=restored17_all
    audit["id17_literal_retained_counts"]={w:actual.get(w,0) for w in restored17}
    audit["id16_literal_source_counts"]=restored16
    audit["id16_literal_all_cleaned_counts"]=restored16_all
    audit["id16_literal_retained_counts"]={w:actual.get(w,0) for w in restored16}
    audit["id16_fuji_context"]=dict(fuji)
    audit["id15_literal_source_counts"]=restored
    audit["id15_literal_all_cleaned_counts"]=restored_all
    # This legacy field retains the frozen ID15 baseline, not the new
    # Siberia series. ID20 actual retained counts are separately verified.
    audit["id15_literal_retained_counts"]={w:(restored[w] if restored[w]>=MIN_TERM_COUNT else 0) if w in engine.SUPERSEDED15 else actual.get(w,0) for w in restored}
    audit["history_literal_source_counts"]=history_literal
    audit["history_literal_retained_counts"]={w:actual.get(w,0) for w in history_literal}
    audit["literal_source_counts"]=raw_literal
    audit["literal_retained_counts"]={w:actual.get(w,0) for w in raw_literal}
    audit["display_only_excluded_search_counts"]={r[0]:r[1] for r in words if r[0] in (engine.ID8_RANK_ONLY|engine.ID9_RANK_ONLY|engine.ID10_RANK_ONLY|engine.ID11_RANK_ONLY|engine.ID12_RANK_ONLY|engine.ID21_RANK_ONLY)}
    # Exact and dynamic display exclusions must never leak into annual public rankings.
    audit["id13_dynamic_excluded_labels"]=index.get("id13_dynamic_excluded_labels",[])
    audit["id13_particle_blocks"]=sum(n for (label,surface,pos),n in engine.BLOCKED.items() if label=="蛾" and surface in ("ガ","が"))
    for key in ("top_frequent","top_phrases","top_widespread_members","top_widespread_meetings"):
        assert not any(engine.extra_display_stop(r[1]) for r in index[key]),(year,key)
    engine.write_json(out/"year-audit.json",audit)
    print("ID_BATCH_YEAR "+json.dumps({k:v for k,v in audit.items() if k in {"year","version","meetings","speech_records","analyzed_speeches","baseline_tokens","retained_words","blocked_morphemes"}},ensure_ascii=False),flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--year",type=int,required=True)
    p.add_argument("--raw",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--raw-run",type=int,required=True)
    p.add_argument("--raw-artifact",required=True)
    p.add_argument("--code",type=Path)
    args=p.parse_args()
    assert 1890<=args.year<=1947
    if args.code:
        one(args.year,args.raw,args.output,args.code,args.raw_run,args.raw_artifact);return
    repo=Path(__file__).resolve().parents[1]
    engine.self_test()
    rules=repo/"research/imperial-diet/imperial_runner.py"
    assert git_blob_hash(rules)==ENGINE_BLOB,"Unexpected change to ID-0.4.0 rules"
    assert git_blob_hash(repo/"scripts/imperial_id5_policy.py")==ID5_BLOB,"Unexpected change to ID-0.5.0 rules"
    assert git_blob_hash(repo/"scripts/imperial_id6_policy.py")==ID6_BLOB,"Unexpected change to ID-0.6.0 rules"
    assert git_blob_hash(repo/"scripts/imperial_id7_policy.py")==ID7_BLOB,"Unexpected change to ID-0.7.0 rules"
    assert git_blob_hash(repo/"scripts/imperial_id8_policy.py")==ID8_BLOB,"Unexpected change to ID-0.8.0 rules"
    assert git_blob_hash(repo/"scripts/imperial_id9_policy.py")==ID9_BLOB,"Unexpected change to ID-0.9.0 rules"
    assert git_blob_hash(repo/"scripts/imperial_id10_policy.py")==ID10_BLOB,"Unexpected change to ID-0.10.0 rules"
    assert git_blob_hash(repo/"scripts/imperial_id11_policy.py")==ID11_BLOB,"Unexpected change to ID-0.11.0 rules"
    assert git_blob_hash(repo/"scripts/imperial_id12_policy.py")==ID12_BLOB,"Unexpected change to ID-0.12.0 rules"
    assert git_blob_hash(repo/"scripts/imperial_id13_policy.py")=="f1b5600aad759b26e4ee4466dffff377d7b3a280","Unexpected ID-0.13.0 parent policy blob"
    assert git_blob_hash(repo/"scripts/imperial_id131_policy.py")=="8b45d6f0011fd345e7ec4e1f824d8d04604d4146","Unexpected ID-0.13.1 parent policy blob"
    assert git_blob_hash(repo/"scripts/imperial_id14_policy.py")==engine.BASE14_BLOB,"Unexpected ID-0.14.0 parent policy blob"
    assert git_blob_hash(repo/"scripts/imperial_id15_policy.py")==engine.BASE15_BLOB,"Unexpected ID-0.15.0 parent policy blob"
    assert git_blob_hash(repo/"scripts/imperial_id16_policy.py")==engine.BASE16_BLOB,"Unexpected ID-0.16.0 parent policy blob"
    assert git_blob_hash(repo/"scripts/imperial_id17_policy.py")==engine.BASE17_BLOB,"Unexpected ID-0.17.0 parent policy blob"
    assert git_blob_hash(repo/"scripts/imperial_id18_policy.py")==engine.BASE18_BLOB,"Unexpected ID-0.18.0 parent policy blob"
    assert git_blob_hash(repo/"scripts/imperial_id19_policy.py")==engine.BASE19_BLOB,"Unexpected ID-0.19.0 parent policy blob"
    assert git_blob_hash(repo/"scripts/imperial_id20_policy.py")==engine.BASE20_BLOB,"Unexpected ID-0.20.0 policy blob"
    assert git_blob_hash(repo/"scripts/imperial_id21_policy.py")=="ffc4236205a0b40e3345244e937a08b7daa13f02","Unexpected ID-0.21.0 policy blob"
    with tempfile.TemporaryDirectory(prefix="id-batch-code-") as work:
        code=Path(work)/VERSION
        engine.stage_code(repo/"scripts",code,VERSION)
        subprocess.run([sys.executable,str(Path(__file__).resolve()),"--year",str(args.year),
                        "--raw",str(args.raw.resolve()),"--output",str(args.output.resolve()),
                        "--raw-run",str(args.raw_run),"--raw-artifact",args.raw_artifact,"--code",str(code)],check=True)

if __name__=="__main__":
    main()
