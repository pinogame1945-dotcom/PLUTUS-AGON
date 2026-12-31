#!/usr/bin/env python3
"""Export annual editorial work packets: exact ranking, source pointers, no invented narratives."""
import argparse
import csv
import json
from pathlib import Path
from trends_history_v6 import YEARS, RUN_ID, REVISION, read, write, check

FIELDS = ["year","rank","word","count","meeting_count","per_10000","lift",
          "reference_per_10000","reference_years_count","score","word_id",
          "source_1","source_2","source_3"]

def cell(value):
    return str(value).replace("|", "｜").replace("\n", " ")

def extract(data, output):
    idx = read(data/"index.json")
    audit = read(data/"audit.json")
    check(idx["source_run"]==RUN_ID and idx["analysis_revision"]==REVISION,"Wrong source")
    check(idx["total_speech_records"]==11275047,"Speech total mismatch")
    check(idx["total_word_year_rows"]==1639668,"v6 aggregate total mismatch")
    check(audit["years"]==80 and len(idx["annual"])==80,"Incomplete annual audit")
    check(len(idx["ranking_excluded_labels"])==259,"Unexpected exclusion policy")
    excluded=set(idx["ranking_excluded_labels"])
    check({"伺い","始め","取り"}<=excluded and not ({"むつ","母体行","人勧"} & excluded),"Review decisions mismatch")
    output.mkdir(parents=True,exist_ok=False)
    rows=[]; all_years=[]
    for info in idx["annual"]:
        y=info["year"]
        rank=read(data/"years"/f"{y}.json")
        check(len(rank["distinctive"])==100,f"{y}: fewer than 100 distinctive words")
        words=[]
        for i,r in enumerate(rank["distinctive"],1):
            sources=rank["evidence"][str(r["word_id"])]
            check(bool(sources) and all(s["date"].startswith(str(y)) for s in sources),f"{y}: missing/wrong source")
            check(r["word"] not in excluded,f"{y}: excluded word in ranking")
            w={"rank":i,**r,"sources":sources}
            words.append(w)
            csvrow={"year":y,"rank":i,**{k:r[k] for k in ("word","count","meeting_count","per_10000","lift","reference_per_10000","score","word_id")},
                    "reference_years_count":len(r["reference_years"])}
            csvrow.update({f"source_{j}":sources[j-1]["url"] if len(sources)>=j else "" for j in (1,2,3)})
            rows.append(csvrow)
        # Extra coverage of terms without sufficiently many reference observations;
        # never blend these into the distinctive ranking or call them first-ever mentions.
        seen={w["word"] for w in words}
        supplements={}
        for kind in ("concentrated","newly_retained"):
            extra=[]
            for r in rank[kind]:
                if r["word"] in seen:
                    continue
                extra.append({**r,"sources":rank["evidence"][str(r["word_id"])]})
                seen.add(r["word"])
                if len(extra)==10: break
            supplements[kind]=extra
        packet={"year":y,"source_run":RUN_ID,"analysis_revision":REVISION,"period":info["period"],
                "tokens":info["tokens"],"speech_records":info["speech_records"],"meetings":info["meetings"],
                "distinctive":words,"supplemental_candidates":supplements,
                "editorial_status":"pending_source_reading",
                "method":idx["method"],"missing":idx["missing"]}
        write(output/"years"/f"{y}.json",packet)
        lines=[f"# {y}年の国会 — 歴史解説の調査資料","",
               f"収録期間: {info['period']['from']}〜{info['period']['until']}｜発言 {info['speech_records']:,}件｜会議 {info['meetings']:,}件",
               "", "特徴語は、収録された他年（3年以上）と比べた名詞1万語当たりの出現率の差と倍率から抽出。倍率は他年の加重平均に対する値。未収録年は0回として扱わない。順位は社会的な重要度や賛否を表すものではない。",
               "", "国会発言の原典候補は語を含む発言の抽出例。本文を確認するまでは歴史的事実や発言意図の根拠にしない。",
               "", "## 特徴語 上位100件","",
               "|順位|ワード|言及回数|1万語当たり|倍率|原典候補|","|---:|---|---:|---:|---:|---|"]
        def links(sources):
            return " / ".join(f"[{cell(s['date'])} {cell(s['speaker'])}]({s['url']})" for s in sources)
        for w in words:
            lines.append(f"|{w['rank']}|{cell(w['word'])}|{w['count']:,}|{w['per_10000']:.2f}|{w['lift']:.1f}倍|{links(w['sources'])}|")
        for kind,title in (("concentrated","少数年に集中して収録された語"),("newly_retained","前年未収録・当年収録の語")):
            if supplements[kind]:
                lines.extend(["",f"## 補足候補：{title}","","|ワード|言及回数|1万語当たり|原典候補|","|---|---:|---:|---|"])
                for w in supplements[kind]:
                    lines.append(f"|{cell(w['word'])}|{w['count']:,}|{w['per_10000']:.2f}|{links(w['sources'])}|")
        (output/"years"/f"{y}.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
        all_years.append({"year":y,"top_words":[r["word"] for r in words[:10]],"rank_count":len(words),
                          "source_links":sum(len(w["sources"]) for w in words),
                          "supplement_count":sum(map(len,supplements.values()))})
    check([x["year"] for x in all_years]==list(YEARS) and len(rows)==8000,"Review coverage mismatch")
    with (output/"distinctive-top100.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=FIELDS);writer.writeheader();writer.writerows(rows)
    result={"source_run":RUN_ID,"analysis_revision":REVISION,"years":80,"rank_rows":len(rows),
            "source_links":sum(x["source_links"] for x in all_years),
            "supplement_count":sum(x["supplement_count"] for x in all_years),"annual":all_years}
    write(output/"index.json",result)
    lines=["# 国会の言葉の80年史 — 歴史解説制作資料","","**v6 集計から抽出した各年上位100語（計8,000件）**。各年のMarkdownとJSONに原典候補を収録。歴史解説本文は未作成・未校閲。","",
           "[全年度CSV](distinctive-top100.csv)","", "|年|上位5語|調査資料|","|---:|---|---|"]
    for r in all_years:
        y=r["year"];lines.append(f"|{y}|{'、'.join(cell(w) for w in r['top_words'][:5])}|[Markdown](years/{y}.md) / [JSON](years/{y}.json)|")
    (output/"README.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print("EDITORIAL_PACKET_AUDIT "+json.dumps({k:v for k,v in result.items() if k!="annual"},ensure_ascii=False))
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--data",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    extract(args.data,args.output)
