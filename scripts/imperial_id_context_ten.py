#!/usr/bin/env python3
"""Stratified source-linked context audit on the ten completed ID 0.4.0 years."""
import json
from collections import Counter,defaultdict
from pathlib import Path
import tempfile,sys
from contextlib import contextmanager

import imperial_runner as engine

# These are observed recurring labels, not an exclusion dictionary. Include
# plausible historical content and ambiguous short labels as negative controls.
TARGETS=set("""
ヲシテ シマシタ デモ テモ トカ キマシテ アリ ヘバ コトニ シタル デゴザイマス
ニナッテ ジテ シイ イト スト 居リマスカラ ホ クハ ッタ 朗 贊成 錢 書記官朗讀
ソレカラ キマシテハ ソレハ ソレデ サウ 居リマスガ ヤウナ シマシテ 就キマシテ
スルコトヲ リマシテ 付キマシテハ 付キマシテ 依リマシテ ニナッテ居
例ヘバ 申上ゲ 矢張 矢張リ 夫レデ 夫レカラ 成ルベク 持ち 收 收入り
臺灣 勸業銀行 參事会 修正說 異議ナシト 異議ナシト呼 朗讀 台湾 勧業銀行
銀行 公債 国立銀行 鉄道 地租
""".split())

def read(p):return json.loads(p.read_text(encoding="utf-8"))

def main():
    repo=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="id5-audit-code-") as d:
        code=Path(d)/"ID-0.4.0"
        engine.stage_code(repo/"scripts",code,"ID-0.4.0")
        sys.path.insert(0,str(code))
        audit()

def audit():
    from imperial_archive_collect import verify_existing,date_window
    from trends_archive import load_month
    from trends_core import month_ranges,clean_speech,chunks,SudachiTerms
    from trends_normalize import modern_spelling,SURFACE_VARIANTS
    tok=SudachiTerms()
    all_rows=defaultdict(lambda:{"forms":Counter(),"samples":[],"selected_sources":0,"matched_sources":0,"years":set(),"matched_years":set()})
    for year in range(1890,1900):
        raw=Path("raw")/("1890" if year==1890 else f"imperial-diet-raw-{year}-full")
        m=verify_existing(raw,year)
        norm=Path("norm")/("first" if year<1895 else "second")/f"imperial-diet-id-0.4.0-year-{year}"
        a=read(norm/"year-audit.json")
        assert a["year"]==year and a["version"]=="ID-0.4.0" and a["speech_records"]==m["speech_records"]
        public=norm/"public";idx=read(public/"index.json");word_index=read(public/"words/index.json")
        # Select up to 3 source utterances per observed label per year,
        # using the aggregate's source links, not random invented contexts.
        by_sid=defaultdict(set)
        for wid,row in enumerate(word_index):
            label=row[0]
            if label not in TARGETS:continue
            ag=all_rows[label];ag["years"].add(year)
            shard=read(public/"words"/("%04d.json"%(wid//idx["word_shard"])))
            seen=set()
            for source_id,count in shard["rows"][wid%idx["word_shard"]][-1]:
                ref=shard["sources"][source_id];sid=ref[0]
                if sid in seen:continue
                seen.add(sid);by_sid[sid].add(label)
                if len(seen)>=3:break
            ag["selected_sources"]+=len(seen)
        found=set()
        first,last=date_window(year)
        for a,b in month_ranges(first,last):
            for meeting in load_month(raw,a,b):
                for speech in meeting.get("speechRecord") or []:
                    sid=speech["speechID"]
                    labels=by_sid.get(sid)
                    if not labels:continue
                    found.add(sid)
                    body,reason=clean_speech(speech)
                    assert not reason,(sid,reason)
                    matched=set()
                    for orig in chunks(body):
                        part=modern_spelling(orig)
                        for x,y in SURFACE_VARIANTS.items():part=part.replace(x,y)
                        # The applied historical replacements preserve length,
                        # except the modern punctuation alias (not present here).
                        if len(part)!=len(orig):continue
                        items=list(tok.engine.tokenize(part,tok.mode))
                        def hit(label,i,j):
                            a,b=items[i].begin(),items[j].end()
                            actual=orig[a:b]
                            analyzed=part[a:b]
                            pos="+".join("/".join(t.part_of_speech()) for t in items[i:j+1])
                            ag=all_rows[label];ag["forms"][(actual,analyzed,pos)]+=1;matched.add(label)
                            if len(ag["samples"])<10 and sum(z["year"]==year for z in ag["samples"])<2:
                                ag["samples"].append({"year":year,"speech_id":sid,"url":speech.get("speechURL"),
                                    "context":orig[max(0,a-9):a]+"【"+actual+"】"+orig[b:b+9],
                                    "surface":analyzed,"pos":pos})
                        for i,item in enumerate(items):
                            if item.part_of_speech()[0]!="名詞":continue
                            label=item.normalized_form()
                            if label in labels:hit(label,i,i)
                            candidate=label
                            for j in range(i+1,min(i+6,len(items))):
                                other=items[j]
                                if not (other.part_of_speech()[0]=="名詞" or other.part_of_speech()[:2]==("接尾辞","名詞的")):break
                                candidate+=other.normalized_form()
                                if candidate in labels:hit(candidate,i,j)
                    for label in matched:
                        all_rows[label]["matched_sources"]+=1
                        all_rows[label]["matched_years"].add(year)
        assert found==set(by_sid),(year,len(found),len(by_sid))
        print("ID5_CONTEXT_YEAR",year,"source_utterances",len(found),flush=True)
    out=Path("context-ten");out.mkdir()
    result={}
    for label,ag in sorted(all_rows.items()):
        row={"word":label,"retained_years":sorted(ag["years"]),"matched_years":sorted(ag["matched_years"]),
             "selected_sources":ag["selected_sources"],"matched_sources":ag["matched_sources"],
             "sample_token_forms":[{"original":x,"analyzed":y,"pos":z,"sample_occurrences":n} for (x,y,z),n in ag["forms"].most_common(8)],
             "examples":ag["samples"]}
        result[label]=row
        print("ID5_CONTEXT "+json.dumps(row,ensure_ascii=False),flush=True)
    engine.write_json(out/"context-audit.json",{"version":"ID-0.4.0","period":[1890,1899],
                       "method":"Up to 3 aggregate-linked utterances per retained label per year; sampled counts are not population counts.",
                       "rows":result})

if __name__=="__main__":main()
