#!/usr/bin/env python3
"""Derive lightweight browsing views from the verified static snapshot, no NDL requests."""
import argparse, hashlib, json
from pathlib import Path

THEMES = [
 ("戦後復興", ["配給","石炭","増産","経済復興","復興"]),
 ("安全保障・防衛", ["自衛隊","安保条約","防衛費","安全保障"]),
 ("公害と環境", ["公害","汚染","環境","地球温暖化"]),
 ("原子力政策", ["原子力","原発","原子力発電所","廃炉"]),
 ("税制", ["消費税","所得税","法人税","税制改革"]),
 ("少子化・子育て", ["少子化","出生率","子育て","保育所"]),
 ("年金制度", ["年金","国民年金","厚生年金","基礎年金"]),
 ("災害と復興", ["震災","津波","復興","防災"]),
 ("感染症と医療", ["感染症","ワクチン","医療費","新型コロナウイルス"]),
 ("技術の変化", ["AI","半導体","デジタル","インターネット"]),
 ("雇用と賃金", ["労働者","賃上げ","雇用","最低賃金"]),
 ("教育", ["義務教育","大学","学費","教員"]),
 ("外交", ["中国","米国","韓国","ロシア"]),
 ("人権と福祉", ["障害者","虐待","人権","差別"]),
 ("女性と社会", ["男女共同参画","女性","育児休業","育児"]),
 ("景気と金融危機", ["不況","バブル","金融危機","リーマンショック"]),
]
def read(p):return json.loads(p.read_text(encoding="utf-8"))
def write(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
def build(root):
    d=root/"data";idx=read(d/"index.json");annual=idx["annual"]
    assert [r["year"] for r in annual]==list(range(1947,2027))
    timelines=[]
    for a in annual:
        y=a["year"];r=read(d/"years"/f"{y}.json")
        assert r["year"]==y
        # Not a chronological assertion: these are the five highest-scoring
        # terms from the validated feature ranking.
        timelines.append({"year":y,"speech_records":a["speech_records"],"meetings":a["meetings"],
                          "tokens":a["tokens"],"partial":a["partial_calendar_year"],
                          "distinctive":[{k:w[k] for k in ("word","count","lift","per_10000","score")} for w in r["distinctive"][:5]],
                          "rising":[{k:w[k] for k in ("word","count","lift","per_10000")} for w in r["rising_yoy"][:3]]})
    write(d/"timeline.json",timelines)
    vocab=set()
    for p in (d/"series").glob("*.json"):
        for w,observations in read(p):
            assert observations
            vocab.add(w)
    assert len(vocab)==idx["unique_retained_words"]
    themes=[];missing=[]
    for title,terms in THEMES:
        matched=[w for w in terms if w in vocab][:4]
        missing.extend(w for w in terms if w not in vocab)
        assert len(matched)>=2, title
        themes.append({"title":title,"words":matched})
    write(d/"themes.json",themes)
    print("EXPLORE_DATA "+json.dumps({"years":len(timelines),"themes":len(themes),"theme_terms":sum(len(t["words"]) for t in themes),"unobserved_terms":missing},ensure_ascii=False))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--site",type=Path,required=True);build(p.parse_args().site)
