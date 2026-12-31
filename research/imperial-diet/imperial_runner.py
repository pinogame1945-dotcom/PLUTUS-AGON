#!/usr/bin/env python3
"""Offline imperial-diet research runner. Versions independent of postwar V6."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

VERSIONS = ("ID-0.1.0", "ID-0.2.0", "ID-0.3.0", "ID-0.4.0")
ID4_AUDIT_RUN = 53002054032
CONTEXT_AUDIT_RUN = 53000789476
UPSTREAM = "48b441ec7d0c82768d1c43fb9d81e036664526a7"
RAW_RUN = 52999174077
RAW_ARTIFACT = 18344177282
HASHES = {
    "1890-11.json.gz": "2d99d8dd10d537e71e276f01a3dfa384d09c57764c1bf776f83797f694e054a0",
    "1890-12.json.gz": "6139a74d4f5ff42fd9142e449684f01bb08392520ba9dbe84aeb36a60befa576",
}
# Exact surface plus normalized label. No general kana ban, and no global
# substitution of homographs (e.g. the literal financial term 仕手).
FORMS = {
    "仕手": ("シテ", "して"), "リマス": ("リマス", "ります"),
    "スル": ("スル", "する"), "イテ": ("イテ", "いて"),
    "ヒマス": ("ヒマス", "ひます"), "シマス": ("シマス", "します"),
    "ニハ": ("ニハ", "には"), "コトハ": ("コトハ", "ことは"),
    "ルト": ("ルト", "ると"), "就イテ": ("就イテ", "就いて", "ついて", "ツイテ"),
    "ナル": ("ナル", "なる"), "スルト": ("スルト", "すると"),
    "デアル": ("デアル", "である"), "デアリマス": ("デアリマス", "であります"),
    "シタ": ("シタ", "した"), "モノハ": ("モノハ", "ものは"),
    "テハ": ("テハ", "ては"), "ルニ": ("ルニ", "るに"),
    "コトヲ": ("コトヲ", "ことを"), "デハ": ("デハ", "では"),
    "ニモ": ("ニモ", "にも"), "ノハ": ("ノハ", "のは"),
    "イマス": ("イマス", "います"), "レバ": ("レバ", "れば"),
    "致シマス": ("致シマス", "致します"), "就イテハ": ("就イテハ", "就いては"),
    "於テハ": ("於テハ", "於ては"), "於テモ": ("於テモ", "於ても"),
    "決仕手": ("決シテ", "決して"), "対仕手": ("対シテ", "対して"),
    "致仕手": ("致シテ", "致して"), "而仕手": ("而シテ", "而して"),
}
# ID-0.3.0: contexts observed in NDL 1890 audit run 53000789476.
# Only exact surface + dictionary label + attested following kana. Literal
# names survive (e.g. 護豐, 甚右衞門). No generic kanji or kana stripping.
CONTEXT_FORMS = {
    ("致", "致"): ("シ", "ス"),
    ("置き", "置"): ("キ", "ク", "カ", "イ"),
    ("至り", "至"): ("リ", "ル", "ツ", "ッ"),
    ("御座", "御座"): ("リ", "イ"),
    ("甚", "甚"): ("ダ",),
    ("辯", "辯"): ("ジ",),
}
# Unambiguous spelling updates attested in full context. 辯 is ambiguous
# in isolation: normalize only the verified lexical compounds.
HISTORICAL_SURFACES = {"辯護士":"弁護士", "辯明":"弁明", "說明":"説明", "讀会":"読会"}
# Exact agenda-ranking exclusion, not search deletion. Preserve the
# specific institutional/legal compounds and possible names.
ID3_RANK_ONLY = frozenset("""
賛成 反対 動議 議場 本員 説明
致 置き 至り 御座 甚 辯 護
本員ハ 就イテ 就イテハ 是レハ 併シナガラ 直チニ ニナツテ居
存ジマス ハ如何 於テモ 如キハ
""".split())
# ID-0.4.0: second 1890 source-context audit, run 53002054032.
# Character sequences are NOT generic regexes. Require exact normalized form
# and its attested analysis surface. Keep actual 馬手, political デモ, and イト
# when the surrounding text does not establish grammatical use.
ID4_FORMS = {
    "馬手":("メテ",), "ヘテ":("ヘテ",), "ヘマス":("ヘマス",),
    "ニナツテ":("ニナツテ",), "トシテ":("トシテ",), "レハ":("レハ",),
    "ンデ":("ンデ",), "イテハ":("イテハ",), "デアルト":("デアルト",),
    "ニシテ":("ニシテ",),
}
ID4_CONTEXT = {("存","存"):("ジ","シ"), ("問い","問"):("ヒマ",)}
ID4_SURFACES = {"答辯":"答弁", "內務省":"内務省"}
ID4_RESTORE_SEARCH = frozenset({"説明","答弁"})
ID4_RANK_ONLY = frozenset("""
カラ 存 問い 答弁 持ち伝 本員蛾 同県同国 望ミマス 於キマシテハ 於キマシテ
云ヘバ 就キマシテハ 先キニ 答え辯 申シマスガ 座リマスカラ ムヲ得
ノコトニ就 スルコトヲ得 座リマスガ
""".split())
WATCH = frozenset(FORMS) | frozenset(ID4_FORMS) | {"致", "辯", "置き", "本員", "御座", "座リマス", "馬手", "甚", "護", "至り", "說明", "説明", "弁護士", "弁護士法", "弁明", "デモ", "イト", "存", "問い", "蛾", "答弁", "内務省"}
SEARCH_WATCH = frozenset(ID3_RANK_ONLY) | ID4_RANK_ONLY | ID4_RESTORE_SEARCH | frozenset(ID4_FORMS) | {"商法","商法施行","予算","規則","議院法","裁判所","弁護士","弁護士法","弁護","弁明","說明","辯護士","辯護士法","投票","議院","議会","護豊","甚右衛門","內務省","内務省","デモ","イト"}
OBSERVED = Counter()
BLOCKED = Counter()
EXCLUDED = Counter()

def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def observe(version, surface, label, pos, following="", preceding=""):
    if label in WATCH:
        OBSERVED[(label, surface, "/".join(pos))] += 1
    # Require exactly an observed discourse form: preserve literal kanji
    # homographs and all other noun arrangements.
    if version in VERSIONS[1:] and surface in FORMS.get(label, ()):
        BLOCKED[(label, surface, "/".join(pos))] += 1
        return True
    if version in VERSIONS[2:] and any(following.startswith(prefix) for prefix in CONTEXT_FORMS.get((label,surface), ())):
        BLOCKED[(label, surface, "/".join(pos))] += 1
        return True
    if version == "ID-0.4.0":
        matched = surface in ID4_FORMS.get(label, ())
        matched |= any(following.startswith(prefix) for prefix in ID4_CONTEXT.get((label,surface), ()))
        # Limited documented forms of the grammatical particle and adjective
        # ending; never reject a standalone event/name デモ or イト.
        matched |= label=="デモ" and surface=="デモ" and (
            following.startswith(("宜シ","御座","御坐","ゴザ")) or preceding.endswith(("どう","ドウ")))
        matched |= label=="イト" and surface=="イト" and preceding.endswith(("無","ナ","な")) and following.startswith(("云","思","認","考","存"))
        matched |= label=="蛾" and surface=="ガ" and preceding.endswith("本員")
        if matched:
            BLOCKED[(label,surface,"/".join(pos))]+=1
            return True
    return False

def check_raw(raw):
    manifest = json.loads((raw / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["calendar_year"] == 1890
    assert (manifest["meetings"], manifest["speech_records"]) == (53, 6769)
    assert {row["file"]: row["sha256"] for row in manifest["months"]} == HASHES
    for filename, digest in HASHES.items():
        assert hashlib.sha256((raw/filename).read_bytes()).hexdigest() == digest
    return manifest

def replace_once(text, old, new):
    assert text.count(old) == 1, (old, text.count(old))
    return text.replace(old, new, 1)

def stage_code(base, target, version):
    shutil.copytree(base, target)
    for name in ("trends_core.py", "trends_metrics.py", "trends_public.py"):
        p = target/name
        old = p.read_text(encoding="utf-8")
        text = old.replace("kokkai.ndl.go.jp", "teikokugikai-i.ndl.go.jp")
        if name == "trends_core.py":
            text = text.replace("/api/meeting", "/api/emp/meeting").replace("/api.html", "/teikoku_api.html")
        if name == "trends_metrics.py":
            text = replace_once(text, "from collections import Counter, defaultdict",
                                "from collections import Counter, defaultdict\nfrom imperial_runner import observe_for_run")
            # Observe candidate-form provenance for both versions. Keep the
            # original baseline and denominator intact before candidate gating.
            anchor = "                if is_person and term is not None:\n"
            patch = "                if observe_for_run(item.surface(), normalized, pos, part[item.end():item.end()+4], part[max(0,item.begin()-4):item.begin()]):\n                    flush();continue\n"
            text = replace_once(text, anchor, patch+anchor)
        assert text != old
        if version == "ID-0.4.0" and name == "trends_core.py":
            text += "\n# ID-0.4.0 restore search-only vocabulary\nSTOP = STOP - frozenset(" + repr(sorted(ID4_RESTORE_SEARCH)) + ")\n"
        p.write_text(text, encoding="utf-8")
    p = target/"trends_normalize.py"
    text = p.read_text(encoding="utf-8")
    text = replace_once(text, "ANALYSIS_REVISION = 6", f"ANALYSIS_REVISION = {version!r}")
    if version in VERSIONS[2:]:
        text += "\n# ID-0.3.0 contextual historical lexical spellings\nSURFACE_VARIANTS.update(" + repr(HISTORICAL_SURFACES) + ")\n"
    if version == "ID-0.4.0":
        text += "\n# ID-0.4.0 attested compound spellings\nSURFACE_VARIANTS.update(" + repr(ID4_SURFACES) + ")\n"
    p.write_text(text, encoding="utf-8")
    if version in VERSIONS[2:]:
        p = target/"trends_stopwords.py"
        text = p.read_text(encoding="utf-8")
        text += "\n# ID-0.3.0 exact search-retained agenda exclusions\nRANKING_STOP = RANKING_STOP | frozenset(" + repr(sorted(ID3_RANK_ONLY)) + ")\n"
        if version == "ID-0.4.0":
            text += "\n# ID-0.4.0 exact discourse aliases; retain search\nRANKING_STOP = RANKING_STOP | frozenset(" + repr(sorted(ID4_RANK_ONLY)) + ")\n"
        p.write_text(text, encoding="utf-8")
    if version == "ID-0.4.0":
        p = target/"trends_experiment.py"
        text = p.read_text(encoding="utf-8")
        text += "\n# ID-0.4.0 allow search-only vocabulary at candidate gate\nAGENDA_STOP = AGENDA_STOP - frozenset(" + repr(sorted(ID4_RESTORE_SEARCH)) + ")\n"
        p.write_text(text, encoding="utf-8")
    p = target/"benchmark_trends_metrics.py"
    text = p.read_text(encoding="utf-8")
    lines = text.splitlines()
    claims = [line for line in lines if 'report["method"]+=' in line]
    assert len(claims) == 4
    text = "\n".join(line for line in lines if 'report["method"]+=' not in line) + "\n"
    method = (" 帝国議会独立研究 " + version +
              "。戦後V6由来の形態素解析・集計規則を基準とし、原典は変更しない。")
    if version == "ID-0.2.0":
        method += " 文語の候補誤抽出を表層形と正規化形の完全一致で抑制する試験。名詞分母は基準版と同一。"
    if version in VERSIONS[2:]:
        method += " 原典文脈で確認した活用断片を後続仮名により抑制。辯護士等の表記を分析用に限定統一。議事進行・曖昧な単独語は検索に残しランキングから除外。表記統一後の名詞分母を計測。"
    if version == "ID-0.4.0":
        method += " 残存する文語断片と辞書誤変換を原典表層形で抑制。デモ・イト等の曖昧語は限定的な文脈のみ対象。説明・答弁は検索に復帰しランキングから除外。"
    text = replace_once(text, '    detail={"version":1,', f'    report["method"]+={method!r}\n    detail={{"version":1,')
    p.write_text(text, encoding="utf-8")

def observe_for_run(surface, label, pos, following="", preceding=""):
    return observe(os.environ["IMPERIAL_RESEARCH_VERSION"], surface, label, pos, following, preceding)

def serialize_counter(counter):
    return [{"normalized": label, "surface": surface, "pos": pos, "count": count}
            for (label, surface, pos), count in sorted(counter.items(), key=lambda x:(-x[1], x[0]))]

def single(raw, out, code, version):
    # The staged module imports this canonical module name; avoid separate
    # counters when Python launches this script as __main__.
    sys.modules["imperial_runner"] = sys.modules[__name__]
    sys.path.insert(0, str(code))
    os.environ["IMPERIAL_RESEARCH_VERSION"] = version
    import benchmark_trends_metrics as bench
    from trends_normalize import ANALYSIS_REVISION
    assert ANALYSIS_REVISION == version
    original = bench.prepare_meeting
    def audited(meeting, tokenizer):
        result = original(meeting, tokenizer)
        EXCLUDED.update(result["excluded"])
        return result
    bench.prepare_meeting = audited
    manifest = check_raw(raw)
    with tempfile.TemporaryDirectory(prefix="imperial-id-") as work:
        bench.run(dt.date(1890,11,1), dt.date(1890,12,31), Path(work), out,
                  raw_archive=raw, source_snapshot=manifest)
    summary = json.loads((out/"summary.json").read_text(encoding="utf-8"))
    index = json.loads((out/"public"/"index.json").read_text(encoding="utf-8"))
    assert summary["normalization"]["version"] == version == index["analysis_revision"]
    assert summary["source_mode"] == "archive" and summary["api_requests"] == 0
    assert (summary["meetings"], summary["speech_records"]) == (53, 6769)
    assert sum(EXCLUDED.values()) + summary["analyzed_speeches"] == 6769
    summary["research"] = {"series":"ID", "version":version, "inherited_engine":"postwar V6",
                           "upstream_commit":UPSTREAM,"source_run":RAW_RUN,"source_artifact":RAW_ARTIFACT,
                           "research_commit":os.environ.get("GITHUB_SHA"), "raw_hashes":HASHES,
                           "rule": {VERSIONS[0]:"unchanged baseline",VERSIONS[1]:"exact surface + normalized form",
                                    VERSIONS[2]:"context-validated morphology + lexical spelling + rank-only exact labels",
                                    VERSIONS[3]:"residual context audit + ambiguous particle protection + restored search-only terms"}[version]}
    if version in VERSIONS[2:]:
        summary["research"]["context_audit_run"]=CONTEXT_AUDIT_RUN
        summary["research"]["context_forms"]=[{"label":k[0],"surface":k[1],"following":v} for k,v in sorted(CONTEXT_FORMS.items())]
        summary["research"]["historical_surface_variants"]=HISTORICAL_SURFACES
        summary["research"]["rank_only"]=sorted(ID3_RANK_ONLY)
    if version == VERSIONS[3]:
        summary["research"]["residual_context_audit_run"]=ID4_AUDIT_RUN
        summary["research"]["residual_exact_forms"]=ID4_FORMS
        summary["research"]["residual_context_rules"]=[{"label":k[0],"surface":k[1],"following":v} for k,v in sorted(ID4_CONTEXT.items())]
        summary["research"]["historical_surface_variants"].update(ID4_SURFACES)
        summary["research"]["rank_only"]=sorted(ID3_RANK_ONLY|ID4_RANK_ONLY)
        summary["research"]["restored_search_terms"]=sorted(ID4_RESTORE_SEARCH)
    write_json(out/"summary.json", summary)
    word_index=json.loads((out/"public"/"words"/"index.json").read_text(encoding="utf-8"))
    search_watch={row[0]:row[1] for row in word_index if row[0] in SEARCH_WATCH}
    audit = {"version":version, "meetings":53, "speech_records":6769,
             "analyzed_speeches":summary["analyzed_speeches"], "excluded":dict(EXCLUDED),
             "baseline_tokens":summary["baseline_tokens"], "retained_words":index["word_count"],
             "top_frequent":[{"rank":i+1,"word":r[1],"count":r[2]} for i,r in enumerate(index["top_frequent"][:30])],
             "top_phrases":[{"rank":i+1,"word":r[1],"count":r[2]} for i,r in enumerate(index["top_phrases"][:30])],
             "blocked_total":sum(BLOCKED.values()),"observed_forms":serialize_counter(OBSERVED),
             "blocked_forms":serialize_counter(BLOCKED),
             "search_watch":search_watch,"diagnostics":summary["normalization"]["diagnostics"],
             "provenance":summary["research"]}
    write_json(out/"research-audit.json", audit)
    return audit

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--single", choices=VERSIONS)
    parser.add_argument("--code", type=Path)
    args = parser.parse_args()
    if args.single:
        single(args.raw, args.output, args.code, args.single)
        return
    raw, out = args.raw.resolve(), args.output.resolve()
    check_raw(raw)
    # Guard against removing an actual homograph; never remove all kana.
    assert observe(VERSIONS[1], "シテ", "仕手", ("名詞",))
    assert not observe(VERSIONS[1], "仕手", "仕手", ("名詞",))
    assert not observe(VERSIONS[1], "ガス", "ガス", ("名詞",))
    assert not observe(VERSIONS[0], "シテ", "仕手", ("名詞",))
    assert observe(VERSIONS[2], "致", "致", ("名詞",), "シマス")
    assert not observe(VERSIONS[2], "致", "致", ("名詞",), "明")
    assert observe(VERSIONS[2], "甚", "甚", ("名詞",), "ダ要用")
    assert not observe(VERSIONS[2], "甚", "甚", ("名詞",), "右衞門")
    assert not observe(VERSIONS[2], "護", "護", ("名詞",), "豐")
    assert observe(VERSIONS[3], "メテ", "馬手", ("名詞",))
    assert not observe(VERSIONS[3], "馬手", "馬手", ("名詞",))
    assert not observe(VERSIONS[3], "デモ", "デモ", ("名詞",), "行進", "反対")
    assert observe(VERSIONS[3], "デモ", "デモ", ("名詞",), "宜シイ", "どう")
    assert not observe(VERSIONS[3], "イト", "イト", ("名詞",), "氏", "")
    assert observe(VERSIONS[3], "イト", "イト", ("名詞",), "認メ", "無")
    assert observe(VERSIONS[3], "存", "存", ("名詞",), "ジマス")
    assert not observe(VERSIONS[3], "存", "存", ("名詞",), "太郎")
    root = Path(__file__).resolve().parents[2]
    audits = []
    with tempfile.TemporaryDirectory(prefix="id-code-") as d:
        for version in VERSIONS:
            code = Path(d)/version
            stage_code(root/"scripts", code, version)
            subprocess.run([sys.executable, str(Path(__file__).resolve()), "--raw", str(raw),
                            "--output", str(out/version), "--single", version, "--code", str(code)], check=True)
            audits.append(json.loads((out/version/"research-audit.json").read_text(encoding="utf-8")))
    a,b,c,d = audits
    assert (a["analyzed_speeches"],a["baseline_tokens"],a["retained_words"]) == (6539,267112,2438)
    assert a["top_frequent"][0]["word"]=="仕手" and a["top_frequent"][0]["count"]==4571
    assert a["excluded"]==b["excluded"] and a["baseline_tokens"]==b["baseline_tokens"]
    assert a["analyzed_speeches"]==b["analyzed_speeches"]
    assert b["blocked_total"]>0
    assert a["observed_forms"]==b["observed_forms"]
    assert c["blocked_total"]>b["blocked_total"]
    assert not (ID3_RANK_ONLY & {r["word"] for r in c["top_frequent"]+c["top_phrases"]})
    # Verify generic procedural words survive in the searchable aggregate.
    for term in ("賛成","反対","動議","本員","議場","商法","予算"):
        assert c["search_watch"].get(term,0)>0, term
    assert c["search_watch"].get("弁護士",0)>0
    assert (c["analyzed_speeches"],c["baseline_tokens"],c["retained_words"])==(6538,266039,2209)
    assert d["blocked_total"]>c["blocked_total"]
    assert not ((ID3_RANK_ONLY|ID4_RANK_ONLY) & {r["word"] for r in d["top_frequent"]+d["top_phrases"]})
    for term in ("説明","答弁","内務省","賛成","反対","商法","予算","弁護士"):
        assert d["search_watch"].get(term,0)>0, term
    compare = {"versions":list(VERSIONS),"meetings":53,"speech_records":6769,"exclusions":a["excluded"],
               "analyzed_speeches":a["analyzed_speeches"],"baseline_tokens":a["baseline_tokens"],
               "retained_before":a["retained_words"],"retained_after":b["retained_words"],
               "blocked_morphemes":b["blocked_total"],
               "blocked_by_label":dict(Counter({label:sum(r["count"] for r in b["blocked_forms"] if r["normalized"]==label)
                                               for label in sorted({r["normalized"] for r in b["blocked_forms"]})})),
               "before":a["top_frequent"][:20],"after":b["top_frequent"][:20],
               "phrases_after":b["top_phrases"][:15],
               "id3": {"analyzed_speeches":c["analyzed_speeches"],"exclusions":c["excluded"],
                       "baseline_tokens":c["baseline_tokens"],"baseline_delta":c["baseline_tokens"]-b["baseline_tokens"],
                       "retained_words":c["retained_words"],"blocked_morphemes":c["blocked_total"],
                       "blocked_by_label":{label:sum(r["count"] for r in c["blocked_forms"] if r["normalized"]==label)
                                            for label in sorted({r["normalized"] for r in c["blocked_forms"]})},
                       "top_frequent":c["top_frequent"],"top_phrases":c["top_phrases"],
                       "search_before":b["search_watch"],"search_after":c["search_watch"],
                       "rank_only":sorted(ID3_RANK_ONLY),"diagnostics":c["diagnostics"],
                       "context_audit_run":CONTEXT_AUDIT_RUN},
               "id4": {"analyzed_speeches":d["analyzed_speeches"],"exclusions":d["excluded"],
                       "baseline_tokens":d["baseline_tokens"],"baseline_delta":d["baseline_tokens"]-c["baseline_tokens"],
                       "retained_words":d["retained_words"],"blocked_morphemes":d["blocked_total"],
                       "blocked_by_label":{label:sum(r["count"] for r in d["blocked_forms"] if r["normalized"]==label)
                                            for label in sorted({r["normalized"] for r in d["blocked_forms"]})},
                       "top_frequent":d["top_frequent"],"top_phrases":d["top_phrases"],
                       "search_before":c["search_watch"],"search_after":d["search_watch"],
                       "rank_only":sorted(ID3_RANK_ONLY|ID4_RANK_ONLY),"diagnostics":d["diagnostics"],
                       "context_audit_run":ID4_AUDIT_RUN},
               "note":"ID-0.4.0 is based on sampled 1890 contexts; not a validated cross-era model. No API calls or Pages deployment."}
    write_json(out/"comparison.json",compare)
    print("ID_RESEARCH_VERIFIED "+json.dumps(compare,ensure_ascii=False),flush=True)

if __name__ == "__main__":
    main()
