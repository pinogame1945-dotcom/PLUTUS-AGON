#!/usr/bin/env python3
"""Reproducible full-year research run; upload aggregates only."""
import argparse
import datetime as dt
import gzip
import json
import tempfile
import time
from collections import Counter,defaultdict
from pathlib import Path

from trends_core import NDLClient,archive_bytes,compact,iter_meetings,month_ranges,write_atomic
from trends_metrics import (MetricsTerms,MIN_TERM_COUNT,DEBATE_STOP,prepare_meeting,observed_reading,
                            prune_nested,collect_metrics,summary)
from trends_public import export_public
from trends_archive import load_month
from trends_stopwords import HARD_NOISE, RANKING_STOP, BOUNDARY_FILLERS, RESTORED_TOPICS, BROAD_TOPICS, COMPOUND_RANK_STOP, content_term, AUDIT_PROTECTED
from trends_normalize import ALIASES,MAX_WIDTH,PROTECTED,ANALYSIS_REVISION,ORTHOGRAPHY,SURFACE_VARIANTS


def run(start,end,work,output,raw_archive=None,source_snapshot=None):
    begun=time.monotonic();client=NDLClient() if raw_archive is None else None;tokenizer=MetricsTerms()
    counts=Counter();readings=defaultdict(set);paths=[];seen=set();speeches=0
    analyzed=0;tokens=0;analyze_seconds=0;cache_bytes=0
    for first,last in month_ranges(start,end):
        month_count=0;month_tokens=0
        partition=load_month(raw_archive,first,last) if raw_archive is not None else iter_meetings(client,first,last)
        for m in partition:
            issue=m["issueID"]
            if issue in seen:raise ValueError("Duplicate meeting across partitions")
            seen.add(issue);month_count+=1;speeches+=len(m.get("speechRecord") or [])
            t=time.monotonic();r=prepare_meeting(m,tokenizer);analyze_seconds+=time.monotonic()-t
            path=work/(issue+".json.gz")
            _,data=archive_bytes(r);write_atomic(path,data);paths.append(path);cache_bytes+=len(data)
            for s in r["speeches"]:
                analyzed+=1;tokens+=s["tokens"];month_tokens+=s["tokens"]
                observed_reading(s,readings);counts.update(s["terms"])
        print("MONTH_METRICS "+json.dumps({"month":first.strftime("%Y-%m"),"meetings":month_count,"tokens":month_tokens},ensure_ascii=False),flush=True)
    if not seen or not tokens:raise ValueError("No analyzable records in selected period")
    if tokens!=sum(tokenizer.base.values()):raise ValueError("Baseline total divergence")
    # Exact hard stops cannot be a retained term or a suppressing parent.
    content_counts=Counter({w:n for w,n in counts.items() if content_term(w) or w in tokenizer.person_terms})
    p=prune_nested(content_counts,tokenizer.nested,tokenizer.lexical,lexical_nested=tokenizer.lexical_nested,protected=PROTECTED | AUDIT_PROTECTED | tokenizer.name_protected)
    chosen={w for w,n in content_counts.items() if n>=MIN_TERM_COUNT and w not in p}
    t=time.monotonic();result=collect_metrics(paths,chosen,readings,[first.strftime("%Y-%m") for first,_ in month_ranges(start,end)]);aggregate_seconds=time.monotonic()-t
    if result["tokens"]!=tokens or any(result["words"][w]["count"]!=counts[w] for w in chosen):
        raise ValueError("Aggregate total divergence")
    # Name evidence is token POS, not a disambiguated real-world identity.
    result["person_name_candidates"]={w:n for w,n in tokenizer.person_terms.items() if w in chosen}
    if any(n>result["words"][w]["count"] for w,n in result["person_name_candidates"].items()):
        raise ValueError("Person POS count exceeds retained term occurrences")
    phrase_words=tokenizer.topic_phrases(chosen)
    report=summary(result,chosen,p,counts,phrase_words=phrase_words)
    report.update({"period":{"from":start.isoformat(),"until":end.isoformat()},"meetings":len(seen),
                   "speech_records":speeches,"analyzed_speeches":analyzed,"internal_cache_gzip_bytes":cache_bytes,
                   "api_requests":client.requests if client is not None else 0,"source_mode":"archive" if raw_archive is not None else "live_api","tokenize_seconds":round(analyze_seconds,3),
                   "aggregate_seconds":round(aggregate_seconds,3),"elapsed_seconds":round(time.monotonic()-begun,3)})
    if source_snapshot is not None:report["source_snapshot"]=source_snapshot
    output.mkdir(parents=True,exist_ok=True)
    report["method"]+=" 議事進行・一般語・元号単独を完全一致で除外。分析テキストの限定的な旧字体と確認済みの記号表記を統一してから形態素解析（分母も変換後の名詞）。複合語ランキングには、連続名詞由来だけでなく辞書内の複合名詞も細粒度形態素解析で判定して含める。出現数の追加加算はしない。"
    report["method"]+=" 全80年の実データで確認した口癖・時点表現・議事進行語等を追加除外。特定の名称を壊さず、一般的な制度・手続き語は検索に残して注目・急上昇・議員等のランキングからのみ除外。従来除外されていた環境・情報を復帰。従来の非人名名詞の分母は維持。"
    report["method"]+=" 単独語の除外と複合語の構成判定を分離。監査で確認した一般的な複合語および情報・環境の単独ラベルは検索に残し、標準ランキングから除外。収録上の発言者・会派・会議種別はランキング対象語がなくても空プロフィールとして保持。"
    report["method"]+=" v6では人名判定形態素を複合語構成と検索に含め（一文字姓も保持）、名詞分母にも人名を加算。人名候補は形態素の判定であり人物同定ではない。監査済み259語の完全一致ランキング除外を適用。検索からは削除しない。"
    detail={"version":1,"period":report["period"],"method":report["method"],**result}
    # Measure the verbose research representation without publishing or storing
    # it. The deliverable consists exclusively of compact, bounded JSON files.
    verbose_bytes=compact(detail)+b"\n"
    report["metrics_json_bytes"]=len(verbose_bytes)
    report["metrics_json_gzip_bytes"]=len(gzip.compress(verbose_bytes,compresslevel=6,mtime=0))
    del verbose_bytes,detail
    report["normalization"]={"version":ANALYSIS_REVISION,"max_noun_span":MAX_WIDTH,"aliases":ALIASES,
        "orthography":{chr(k):v for k,v in ORTHOGRAPHY.items()}, "surface_variants":SURFACE_VARIANTS,
        "phrase_count":len(phrase_words),
        "protected_terms":sorted(PROTECTED),"alias_matches":[{"raw":raw,"canonical":word,"matches":n}
            for (raw,word),n in sorted(tokenizer.alias_hits.items())],
        "diagnostics":dict(tokenizer.diagnostics),
        "person_pos_retained_labels":len(result["person_name_candidates"]),
        "name_protected_labels":len(tokenizer.name_protected & chosen)}
    focus=set(ALIASES)|set(ALIASES.values())|{"政治資金規正","政治資金","安全保障","子ども家庭","子ども家庭庁","男女共同","男女共同参画","生成AI","東日本大震災","消費税","原子力発電所","リーマンショック","経済","日本国憲法","森友学園","加計学園","袴田","袴田事件","安倍","安倍晋三","高市","高市早苗","林","菅","むつ","母体行","人勧","伺い","始め","取り"}
    report["normalization_focus"]=[{"word":w,"candidates":counts[w],"retained":w in chosen,
        "suppression":p.get(w),"member_count":result["words"][w]["member_count"] if w in chosen else None}
        for w in sorted(focus)]
    report["debate_stopwords"]=len(DEBATE_STOP|HARD_NOISE)
    report["stopword_policy"]={"hard_noise":sorted(HARD_NOISE),"boundary_fillers":sorted(BOUNDARY_FILLERS),
                               "ranking_only":sorted(RANKING_STOP),"restored_topics":sorted(RESTORED_TOPICS),
                               "broad_topics":sorted(BROAD_TOPICS),"generic_compounds":sorted(COMPOUND_RANK_STOP)}
    report["removed_baseline_words"]=[{"word":w,"count":tokenizer.base[w]} for w in
        sorted(DEBATE_STOP|HARD_NOISE,key=lambda w:(-tokenizer.base[w],w)) if tokenizer.base[w]][:50]
    t=time.monotonic()
    report["public"]=export_public(result,report,output/"public")
    report["export_seconds"]=round(time.monotonic()-t,3)
    report["public"]["reduction_pct"]=round(100*(1-report["public"]["bytes"]/report["metrics_json_bytes"]),2)
    report["elapsed_seconds"]=round(time.monotonic()-begun,3)
    write_atomic(output/"summary.json",compact(report)+b"\n")
    print("METRICS_RESULT "+json.dumps(report,ensure_ascii=False),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument("--from-date",default="2025-01-01");p.add_argument("--until-date",default="2025-12-31")
    p.add_argument("--output",type=Path,required=True);p.add_argument("--raw-archive",type=Path);args=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="agon-metrics-") as d:
        run(dt.date.fromisoformat(args.from_date),dt.date.fromisoformat(args.until_date),Path(d),args.output,raw_archive=args.raw_archive)
if __name__=="__main__":main()



