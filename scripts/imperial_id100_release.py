#!/usr/bin/env python3
"""Finalize Imperial Diet ranking ID-1.0.0 from verified ID-0.21.0 annual artifacts.
No retokenization, source fetching, count editing, or Pages deployment.
"""
from __future__ import annotations
import argparse, hashlib, json, os, tempfile
from pathlib import Path
from collections import Counter
import imperial_history_id21 as history
import imperial_id21_policy as policy

VERSION="ID-1.0.0"
NORMALIZATION_REVISION="ID-0.21.0"
SOURCE_RUN=53248217452
SOURCE_COMMIT="711bdd68ca20c482b89847ca7d292364fa098d60"
SOURCE_INTEGRATED_ARTIFACT=18445819884
SOURCE_ZIP_SHA256="18b5b01b555c928eb8402576fc45ffea32f555c72223556a5d024c3e809461a1"
SOURCE_TREE_SHA256="1b7f799c2c73a7b1f1bebbbe3bcd9d2b41e0ea249fed557e35c1aaa37edbe8e8"
FROZEN_POLICY_BLOB="ffc4236205a0b40e3345244e937a08b7daa13f02"
FROZEN_HISTORY_BLOB="c78ec6f4c513dfcaac7a36efe4094fa2b3277d8e"
EXACT=frozenset(("ノデアル","スコトハ","メマシタ"))
YEAR_ONLY={1890:frozenset(("スルガ","サレタ"))}
RANKS=("distinctive","frequent","rising_yoy","rising_5y","newly_retained","concentrated")
TOP_FIELDS=("top_frequent","top_phrases","top_widespread_members","top_widespread_meetings")

def read(p):return json.loads(p.read_text(encoding="utf-8"))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def blob(p):
    b=p.read_bytes()
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def tree_digest(p):
    h=hashlib.sha256()
    for f in sorted(p.rglob("*"),key=lambda f:f.relative_to(p).as_posix()):
        if f.is_file():
            h.update(f.relative_to(p).as_posix().encode());h.update(b"\0");h.update(bytes.fromhex(sha(f)))
    return h.hexdigest()
def check(a,msg):
    if not a:raise ValueError(msg)
def names(rows):return [r["word"] for r in rows]
def write(p,obj):history.write(p,obj)

def release(annual_root,prior,output):
    check(not output.exists(),"Refusing to overwrite release")
    check(tree_digest(prior)==SOURCE_TREE_SHA256,"Prior integrated tree differs from verified artifact")
    check(blob(Path(policy.__file__))==FROZEN_POLICY_BLOB,"Frozen policy differs")
    check(blob(Path(history.__file__))==FROZEN_HISTORY_BLOB,"Frozen ranking formula differs")
    check({p.name for p in annual_root.iterdir() if p.is_dir()}=={f"{history.PREFIX}{y}" for y in history.YEARS},"Annual artifact set mismatch")
    prev=read(prior/"batch-review/comparison.json")
    check(prev["complete_years"]==58 and prev["new_flagged_top200_slots"]==0,"ID21 result was not verified")
    oldroot=prior/"id21-history";oldix=read(oldroot/"index.json")
    check(oldix["source_run"]==SOURCE_RUN and oldix["analysis_revision"]==NORMALIZATION_REVISION,"Source revision mismatch")
    check(not EXACT & set(oldix["ranking_excluded_labels"]),"Already excluded labels")
    check(not YEAR_ONLY[1890] & set(oldix["ranking_excluded_by_year"].get("1890",[])),"Already scoped label")
    annual={y:history.load_year(annual_root,y) for y in history.YEARS}
    # Validate every source snapshot and every source count/word ID via the
    # original, unmodified history builder before making a release.
    history.RUN_ID=SOURCE_RUN
    with tempfile.TemporaryDirectory(prefix="id100-verify-") as tmp:
        rebuilt=Path(tmp)/"history"
        history.build(annual,rebuilt)
        check(tree_digest(rebuilt)==tree_digest(oldroot),"Rebuilt ID21 history differs from verified source")
    unchanged={y:sha(annual_root/f"{history.PREFIX}{y}"/"public/words/index.json") for y in history.YEARS}
    output.mkdir(parents=True)
    finalroot=output/"id100-history"
    # A process-local adapter to the frozen builder. All count rows,
    # source IDs, scoring formula and normalization data are untouched.
    old_rank=policy.ID21_RANK_ONLY;old_scope=policy.scoped_rank_only;old_global=policy.global_extra_display_stop
    old_rev=history.REVISION
    def scope(y=None):
        if y is None:y=os.environ.get("IMPERIAL_RESEARCH_YEAR")
        return old_scope(y)|YEAR_ONLY.get(int(y),frozenset()) if y else old_scope(y)
    def global_stop(w):return w in EXACT or old_global(w)
    try:
        policy.ID21_RANK_ONLY=old_rank|EXACT
        policy.scoped_rank_only=scope
        policy.global_extra_display_stop=global_stop
        history.REVISION=VERSION
        updated={y:{**a,"excluded":a["excluded"]|EXACT|YEAR_ONLY.get(y,frozenset())} for y,a in annual.items()}
        ix=history.build(updated,finalroot)
    finally:
        policy.ID21_RANK_ONLY=old_rank;policy.scoped_rank_only=old_scope;policy.global_extra_display_stop=old_global
        history.REVISION=old_rev
    ix["normalization_revision"]=NORMALIZATION_REVISION
    ix["ranking_revision"]=VERSION
    ix["release_provenance"]={"source_run":SOURCE_RUN,"source_workflow_commit":SOURCE_COMMIT,
        "source_integrated_artifact":SOURCE_INTEGRATED_ARTIFACT,"source_integrated_zip_sha256":SOURCE_ZIP_SHA256,
        "source_tree_sha256":SOURCE_TREE_SHA256,"release_workflow_run":int(os.environ.get("GITHUB_RUN_ID","0")),
        "release_workflow_commit":os.environ.get("GITHUB_SHA"),
        "ranking_only_exact":sorted(EXACT),"ranking_only_by_year":{str(y):sorted(ws) for y,ws in YEAR_ONLY.items()},
        "ranking_policy_frozen":True,"raw_reanalysis":False}
    ix["method"]["finalization"]="ID-1.0.0 uses the unchanged ID-0.21.0 retained-word counts and word IDs; three exact grammar labels and two 1890-only grammar labels excluded from display rankings."
    write(finalroot/"index.json",ix)
    check(oldix["annual"]==ix["annual"],"Annual metadata/counts changed")
    for key in ("total_speech_records","total_word_year_rows","unique_retained_words","orthography","series_shards"):
        check(ix[key]==oldix[key],f"Changed invariant {key}")
    check(tree_digest(oldroot/"series")==tree_digest(finalroot/"series"),"Search series changed")
    check(all(unchanged[y]==sha(annual_root/f"{history.PREFIX}{y}"/"public/words/index.json") for y in history.YEARS),"Annual word indices changed")
    check(ix["total_speech_records"]==1747478 and ix["total_word_year_rows"]==718449,"Unexpected source totals")
    check(sum(a["meetings"] for a in ix["annual"])==26143 and sum(a["tokens"] for a in ix["annual"])==120401642
          and sum(a["analyzed_speeches"] for a in ix["annual"])==1664328,"Unexpected source totals")
    # Exact delta only: each retained previously-ranked row is numerically
    # identical, including IDs, counts and every score.
    deltas=[];flagged_before=Counter();new_top200=[];overview_hits=[];overview_overrides={}
    for y in history.YEARS:
        before=read(oldroot/"years"/f"{y}.json")
        after=read(finalroot/"years"/f"{y}.json")
        exclude=EXACT|YEAR_ONLY.get(y,frozenset())
        check(before["distinctive"][:100]==after["distinctive"][:100],f"{y}: top100 changed")
        check(len(before["distinctive"])==len(after["distinctive"])==200,f"{y}: top200 length")
        for view in RANKS:
            b,a=before[view],after[view]
            old_lookup={v["word"]:v for v in b}
            new_lookup={v["word"]:v for v in a}
            removed=[w for w in names(b) if w not in new_lookup]
            added=[w for w in names(a) if w not in old_lookup]
            check(set(removed)<=exclude,f"{y} {view}: unrelated rank lost")
            check(not (set(names(a))&exclude),f"{y} {view}: final exclusion leaked")
            check(all(old_lookup[w]==new_lookup[w] for w in old_lookup.keys()&new_lookup.keys()),f"{y} {view}: a shared row changed")
            if removed or added:
                deltas.append({"year":y,"view":view,"removed":removed,"added":added})
                flagged_before.update(removed)
                if view=="distinctive":new_top200.extend({"year":y,"word":w,"rank":names(a).index(w)+1} for w in added)
        # Original annual member/word/source shards remain immutable. The
        # release supplies a per-year display policy overlay keyed to those
        # source indices; existing annual overview lists are audited.
        source_index=read(annual_root/f"{history.PREFIX}{y}"/"public/index.json")
        hits={k:[v[1] for v in source_index[k] if v[1] in exclude] for k in TOP_FIELDS}
        if any(hits.values()):
            overview_hits.append({"year":y,"hits":hits})
            # For this observed 1890 meeting-spread case the frozen ordering
            # and fields are recoverable verbatim from the full word index.
            # Refuse to silently truncate a phrase ranking or change the formula.
            check(y==1890 and hits["top_widespread_meetings"]==["スルガ"] and not any(hits[k] for k in TOP_FIELDS if k!="top_widespread_meetings"),("Unexpected annual rank impact",y,hits))
            source_words=read(annual_root/f"{history.PREFIX}{y}"/"public/words/index.json")
            old_excluded=set(source_index["ranking_excluded_labels"])
            def meeting_top(extra):
                ranked=sorted(((wid,r) for wid,r in enumerate(source_words) if r[0] not in old_excluded|extra),key=lambda wr:(-wr[1][3],-wr[1][4],-wr[1][1],wr[1][0]))[:50]
                return [[wid,r[0],r[1],r[4],r[5],r[3]] for wid,r in ranked]
            old_top=meeting_top(set())
            check(old_top==source_index["top_widespread_meetings"],"Annual source overview formula mismatch")
            new_top=meeting_top(exclude)
            check([r[1] for r in new_top if r not in old_top]==["帝国"],"Unexpected annual meeting-rank replacement")
            check(not any(r[1] in exclude for r in new_top),"Annual overview exclusion leaked")
            overview_overrides[str(y)]={"top_widespread_meetings":new_top}
    check(sum(flagged_before.values())==6,("Unexpected existing displayed rank hits",flagged_before))
    check({(r["year"],r["word"]) for r in new_top200}=={(1890,"中村"),(1890,"俸給"),(1903,"明言")},"Unexpected replacement feature words")
    check(set(overview_overrides)=={"1890"},("Annual overview override mismatch",overview_hits))
    # These are separate display policies, not mutation of ID21 word data.
    overlays={str(y):sorted(EXACT|YEAR_ONLY.get(y,frozenset())) for y in history.YEARS}
    write(output/"release-audit"/"annual-display-overlay.json",{"ranking_revision":VERSION,
        "normalization_revision":NORMALIZATION_REVISION,"source_run":SOURCE_RUN,
        "apply_to":"ranking labels only (including monthly/profile ranking renderers if used); never filter search series/word lookups",
        "additional_rank_exclusions_by_year":overlays,"source_word_indices_sha256":unchanged,"annual_overview_overrides":overview_overrides})
    manifest={"version":VERSION,"normalization_revision":NORMALIZATION_REVISION,"publication":False,"source_run":SOURCE_RUN,
        "source_workflow_commit":SOURCE_COMMIT,"source_integrated_zip_sha256":SOURCE_ZIP_SHA256,
        "source_tree_sha256":SOURCE_TREE_SHA256,"source_history_rebuilt_identically":True,
        "complete_years":58,"annual_word_indices_unchanged":58,"search_series_unchanged":True,
        "raw_api_requests":0,"retokenized_speeches":0,"speech_records":ix["total_speech_records"],
        "analyzed_speeches":1664328,"meetings":26143,"baseline_tokens":120401642,"word_year_rows":ix["total_word_year_rows"],
        "top100_slots_unchanged":5800,"top200_slots":11600,"old_ranked_hits_removed":dict(flagged_before),
        "new_feature_top200_slots":len(new_top200),"new_top200":new_top200,"rank_deltas":deltas,
        "global_rank_exclusions_added":sorted(EXACT),"year_rank_exclusions_added":{str(y):sorted(v) for y,v in YEAR_ONLY.items()},
        "rankings_tree_sha256":tree_digest(finalroot),"annual_overview_hits":overview_hits,"annual_overview_replacement":{"1890":{"top_widespread_meetings":"帝国"}},
        "known_unresolved_labels":["冷や (1894)","告げ (1890)","村々 (1917)","団体法 (1939)"],
        "scope_note":"The audit-based release does not imply error-free morphology; unresolved original four slots retained. The 1890 スルガ and サレタ were confirmed grammar in three representative speeches each and withheld only in 1890. ID21 source annual artifacts remain unchanged."}
    write(output/"release-audit"/"manifest.json",manifest)
    print("ID100_FINAL_RELEASE_VERIFIED "+json.dumps(manifest,ensure_ascii=False,sort_keys=True),flush=True)
    return manifest

if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--annual",required=True,type=Path);ap.add_argument("--prior",required=True,type=Path);ap.add_argument("--output",required=True,type=Path)
    a=ap.parse_args();release(a.annual,a.prior,a.output)
