#!/usr/bin/env python3
"""Read-only ID-0.10.0 -> ID-0.11.0 side-effect audit.
Reconcile changed speech membership and baseline token deltas against frozen
year artifacts. Inspect literal 大東亞/大東亜 occurrences and token boundaries.
Do not modify raw archives, normalized artifacts, or ranking policies.
"""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import imperial_id11_policy as engine

OLD="ID-0.10.0"
NEW="ID-0.11.0"
OLD_BLOB="2f359adf95ba105902111c0226979802428b8c17"
NEW_BLOB="3f74384f49421b47fdcf25a2c3d2980f477613fb"
GLYPHS=engine.ORTHOGRAPHY
TARGET=re.compile(r"大東[亞亜]")
REVIEW={1927:"宗",1928:"太",1942:"隨ヒマシテ",1943:"隨ヒマシテ",1944:"隨ヒマシテ"}

def read(p):return json.loads(p.read_text(encoding="utf-8"))
def write(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def ranked(c,n=25):
    return [{"label":v,"count":k} for v,k in c.most_common(n)]
def source(s,m):
    return {"id":s["speechID"],"date":m["date"],"speaker":s.get("speaker"),"url":s.get("speechURL")}
def safe_context(body,at):
    return body[max(0,at-15):at+22]
def get_sample_refs(path, label):
    if not label:return {}
    idx=read(path/"public"/"index.json")
    rows=read(path/"public"/"words"/"index.json")
    for wid,r in enumerate(rows):
        if r[0]!=label:continue
        shard=read(path/"public"/"words"/("%04d.json"%(wid//idx["word_shard"])))
        refs=shard["rows"][wid%idx["word_shard"]][-1]
        picks=list(range(min(4,len(refs))))
        if len(refs)>4:picks.extend([len(refs)//2,len(refs)-1])
        return {shard["sources"][refs[i][0]][0]:refs[i][1] for i in picks}
    return {}
def family(path):
    rows=read(path/"public"/"words"/"index.json")
    return {r[0]:r[1] for r in rows if TARGET.search(r[0])}
def suppression(path):
    s=read(path/"summary.json")
    return [r for r in s.get("suppressed",[]) if r["word"] in ("大東亞","大東亜")]

def audit(year,raw,old,new,out):
    from imperial_archive_collect import verify_existing,date_window
    from trends_archive import load_month
    from trends_core import clean_speech,chunks,month_ranges,normalize_term,SudachiTerms
    from trends_metrics import person_label,MetricsTerms
    import trends_metrics as metrics
    from trends_normalize import ORTHOGRAPHY,SURFACE_VARIANTS
    olda=read(old/"year-audit.json");newa=read(new/"year-audit.json")
    olds=read(old/"summary.json");news=read(new/"summary.json")
    assert olda["year"]==newa["year"]==year
    assert olda["version"]==OLD and newa["version"]==NEW
    assert olda["provenance"]["rules_blob"]==OLD_BLOB
    assert newa["provenance"]["rules_blob"]==NEW_BLOB
    assert newa["provenance"]["previous_rules_blob"]==OLD_BLOB
    m=verify_existing(raw,year);digest=hashlib.sha256((raw/"manifest.json").read_bytes()).hexdigest()
    for a in (olda,newa):
        assert a["provenance"]["source_manifest_sha256"]==digest
        assert (a["meetings"],a["speech_records"])==(m["meetings"],m["speech_records"])
    before_map={ord(k):v for k,v in olds["normalization"]["orthography"].items()}
    after_map={ord(k):v for k,v in news["normalization"]["orthography"].items()}
    assert after_map==ORTHOGRAPHY
    assert before_map|str.maketrans(GLYPHS)==after_map
    assert olds["normalization"]["surface_variants"]==news["normalization"]["surface_variants"]==SURFACE_VARIANTS
    assert olds["normalization"]["aliases"]==news["normalization"]["aliases"]
    tok=SudachiTerms()
    def spell(text,table):
        text=text.translate(table)
        for a,b in SURFACE_VARIANTS.items():text=text.replace(a,b)
        return text
    def inspect(text):
        accepted=[];occ=[]
        for part in chunks(text):
            items=list(tok.engine.tokenize(part,tok.mode))
            for t in items:
                p=t.part_of_speech()
                if p[0]!="名詞" or p[1]=="数詞":continue
                term=person_label(t.normalized_form()) if p[1:3]==("固有名詞","人名") else normalize_term(t.normalized_form())
                if term is not None:accepted.append(term)
            for mat in TARGET.finditer(part):
                a,b=mat.span()
                span=" + ".join(t.surface()+"|"+t.normalized_form()+"|"+"/".join(t.part_of_speech()[:3]) for t in items if t.begin()<b and t.end()>a)
                occ.append(span or "(none)")
        return accepted,occ
    # Verify the optimized membership predicate against the actual MetricsTerms
    # implementation for a bounded, deterministic set of changed texts.
    actual_checks=0
    def check_actual(body,table,expected):
        original=metrics.modern_spelling
        try:
            metrics.modern_spelling=lambda s:s.translate(table)
            real=MetricsTerms()
            got=[v for segment in real(body) for v in segment]
            assert got==expected,(year,"baseline classifier differs from MetricsTerms")
        finally:
            metrics.modern_spelling=original
    lost=[];gained=[];lost_labels=Counter();gain_labels=Counter();lost_glyphs=Counter();gained_glyphs=Counter()
    lost_patterns=Counter();gain_patterns=Counter();transitions=Counter();raw_reasons=Counter()
    excluded_delta=Counter(newa["excluded"]);excluded_delta.subtract(olda["excluded"])
    changed=0;token_delta=0;eligible=0;literal=0;literal_unmatched=0;raw_total=0
    target_candidate=Counter();selected_label=REVIEW.get(year)
    sample_refs=get_sample_refs(new,selected_label);review_samples=[]
    first,last=date_window(year)
    for a,b in month_ranges(first,last):
        for meeting in load_month(raw,a,b):
            if meeting.get("imageKind")!="会議録":
                n=len(meeting.get("speechRecord") or []);raw_total+=n;raw_reasons["non_meeting"]+=n
                continue
            for speech in meeting.get("speechRecord") or []:
                raw_total+=1
                body,reason=clean_speech(speech)
                if reason:raw_reasons[reason]+=1;continue
                eligible+=1
                glyphs=sorted(set(body)&set(GLYPHS))
                has_target=bool(TARGET.search(body))
                if has_target:literal+=len(TARGET.findall(body))
                if speech["speechID"] in sample_refs:
                    # Raw snippets are illustrative; a retained source reference
                    # is not proof that this substring caused the scored label.
                    regex=re.escape(selected_label)
                    if selected_label=="隨ヒマシテ":regex=r"[隨随]ヒマシテ"
                    matches=list(re.finditer(regex,body))
                    review_samples.append({**source(speech,meeting),"word":selected_label,"indexed_count":sample_refs[speech["speechID"]],
                        "literal_contexts":[safe_context(body,x.start()) for x in matches[:4]],"literal_count":len(matches)})
                if not glyphs and not has_target:continue
                before=spell(body,before_map);after=spell(body,after_map)
                if before==after and not has_target:continue
                old_terms,old_occ=inspect(before)
                new_terms,new_occ=inspect(after) if before!=after else (old_terms,old_occ)
                if has_target:
                    literal_unmatched+=abs(len(TARGET.findall(body))-len(old_occ))+abs(len(TARGET.findall(body))-len(new_occ))
                    for x,y in zip(old_occ,new_occ):transitions[(x,y)]+=1
                    # Sample actual candidate emits on literal-bearing speeches,
                    # independent of subsequent global nested pruning or threshold.
                    for label,table in (("before",before_map),("after",after_map)):
                        original=metrics.modern_spelling
                        try:
                            metrics.modern_spelling=lambda s,table=table:s.translate(table)
                            mt=MetricsTerms();list(mt(body))
                            if mt.pending:
                                for w,n in mt.pending[0].items():
                                    if TARGET.search(w):target_candidate[(label,w)]+=n
                        finally:metrics.modern_spelling=original
                if before==after:continue
                changed+=1;token_delta+=len(new_terms)-len(old_terms)
                if actual_checks<8 or ((bool(old_terms)!=bool(new_terms)) and actual_checks<16):
                    check_actual(body,before_map,old_terms);check_actual(body,after_map,new_terms);actual_checks+=1
                if bool(old_terms)==bool(new_terms):continue
                d={**source(speech,meeting),"glyphs":glyphs,"old_terms":old_terms,"new_terms":new_terms}
                if old_terms:
                    lost.append(d);lost_labels.update(old_terms);lost_glyphs.update(glyphs);lost_patterns[tuple(old_terms)]+=1
                    if len(lost)<=12:d["context"]=safe_context(body,min(i for i,c in enumerate(body) if c in GLYPHS))
                else:
                    gained.append(d);gain_labels.update(new_terms);gained_glyphs.update(glyphs);gain_patterns[tuple(new_terms)]+=1
                    if len(gained)<=12:d["context"]=safe_context(body,min(i for i,c in enumerate(body) if c in GLYPHS))
    expected_speech=newa["analyzed_speeches"]-olda["analyzed_speeches"]
    expected_tokens=newa["baseline_tokens"]-olda["baseline_tokens"]
    assert raw_total==m["speech_records"]
    assert sum(raw_reasons.values())+eligible==raw_total
    assert all(v==0 for k,v in excluded_delta.items() if k!="no_terms"),dict(excluded_delta)
    assert excluded_delta["no_terms"]==-expected_speech
    assert len(gained)-len(lost)==expected_speech,(year,len(lost),len(gained),expected_speech)
    assert token_delta==expected_tokens,(year,token_delta,expected_tokens)
    report={"year":year,"manifest_sha256":digest,"speech_records":raw_total,"meetings":m["meetings"],"before_analyzed":olda["analyzed_speeches"],"after_analyzed":newa["analyzed_speeches"],
            "before_excluded":olda["excluded"],"after_excluded":newa["excluded"],"excluded_delta":dict(excluded_delta),
            "changed_analysis_speeches":changed,"baseline_checks_against_engine":actual_checks,"lost_count":len(lost),"gained_count":len(gained),
            "speech_delta":expected_speech,"token_delta":token_delta,"lost_labels":dict(lost_labels),"gained_labels":dict(gain_labels),"lost_glyphs":dict(lost_glyphs),"gained_glyphs":dict(gained_glyphs),
            "lost_patterns":[{"terms":list(k),"count":v} for k,v in lost_patterns.most_common(30)],
            "gain_patterns":[{"terms":list(k),"count":v} for k,v in gain_patterns.most_common(30)],
            "lost_examples":lost[:8],"gained_examples":gained[:8],
            "target":{"literal_occurrences":literal,"unmatched_token_span_sides":literal_unmatched,"matched_transition_pairs":sum(transitions.values()),
                      "transitions":[{"before":x,"after":y,"count":v} for (x,y),v in transitions.most_common()],
                      "literal_speech_candidate_counts":{side:{w:n for (s,w),n in target_candidate.items() if s==side} for side in ("before","after")},
                      "retained_before":family(old),"retained_after":family(new),"suppression_before":suppression(old),"suppression_after":suppression(new)},
            "review_samples":review_samples}
    write(out/f"{year}.json",report)
    write(out/f"{year}-speech-ids.json",{"lost":lost,"gained":gained})
    print("ID11_EFFECT_YEAR "+json.dumps({k:report[k] for k in ("year","speech_records","changed_analysis_speeches","baseline_checks_against_engine","lost_count","gained_count","speech_delta","token_delta","lost_glyphs","lost_labels","excluded_delta")},ensure_ascii=False),flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--year",type=int,required=True);p.add_argument("--raw",type=Path,required=True)
    p.add_argument("--old",type=Path,required=True);p.add_argument("--new",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    repo=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="id11-side-effects-") as d:
        stage=Path(d)/"stage";engine.stage_code(repo/"scripts",stage,NEW)
        sys.path.insert(0,str(stage))
        audit(args.year,args.raw,args.old,args.new,args.output)
if __name__=="__main__":main()
