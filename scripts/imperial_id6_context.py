#!/usr/bin/env python3
"""Source-linked audit across 1890–1909, using frozen ID-0.5.0 tokenizer.
Selected contexts and form/neighbor counts are diagnostic samples, not random
population estimates. Retain source-linked evidence separately from rankings.
"""
import json,sys,tempfile
from pathlib import Path
from collections import Counter,defaultdict
import imperial_id5_policy as engine

TARGETS=set("""
サウシテ デモ リマスガ ヒマスガ コトガ ケテ マス ソレヲ チヨット ソレデハ
ケル スルニ ヒタイ モノヲ クト リニ トハ モノガ ノタメニ ナイト 申上ゲマス キマス 積リデアリマス
シク ラバ ヘル リマスカラ 於ケル 対シテハ 已ムヲ得 矢張 收 収 朗 アリ スト イト ホ ジテ
抵當 抵當権 鑛業 鑛山 內地 大藏 大藏省 囘 擴張 奬勵 參事会 勸業銀行 修正說
タバコ 煙草 銭 錢 台湾 公債 鉄道 銀行 地租 刑法 耕地整理 鉄道財団 財団 会社
""".split())

def read(p):return json.loads(p.read_text(encoding="utf-8"))

def main():
    repo=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="id6-audit-code-") as d:
        code=Path(d)/engine.VERSION
        engine.stage_code(repo/"scripts",code,engine.VERSION)
        sys.path.insert(0,str(code))
        audit()

def audit():
    from imperial_archive_collect import verify_existing,date_window
    from trends_archive import load_month
    from trends_core import month_ranges,clean_speech,chunks,SudachiTerms,normalize_term
    from trends_metrics import person_label
    from trends_experiment import piece_form
    from trends_normalize import modern_spelling,SURFACE_VARIANTS
    for d in ("first","second"):
        report=read(Path("comparison")/d/"comparison.json")
        assert report["version"]==engine.VERSION
        TARGETS.update(r["word"] for r in report["review_candidates"])
    tok=SudachiTerms()
    rows=defaultdict(lambda:{"forms":Counter(),"left":Counter(),"right":Counter(),"samples":[],
                              "selected_sources":0,"matched_sources":0,"years":set(),"matched_years":set()})
    verified=[]
    for year in range(1890,1910):
        raw=Path("raw")/({1890:"1890",1905:"1905"}.get(year,f"imperial-diet-raw-{year}-full"))
        m=verify_existing(raw,year)
        norm=Path("norm")/("first" if year<1900 else "second")/f"imperial-diet-id-0.5.0-year-{year}"
        a=read(norm/"year-audit.json")
        assert a["year"]==year and a["version"]==engine.VERSION and a["speech_records"]==m["speech_records"]
        assert a["provenance"]["rules_blob"]=="7a1a906df447fed1f54fd2b2fe73586a650cffe9"
        public=norm/"public";idx=read(public/"index.json");word_index=read(public/"words/index.json")
        by_sid=defaultdict(set)
        for wid,row in enumerate(word_index):
            label=row[0]
            if label not in TARGETS:continue
            ag=rows[label];ag["years"].add(year)
            shard=read(public/"words"/("%04d.json"%(wid//idx["word_shard"])))
            refs=shard["rows"][wid%idx["word_shard"]][-1]
            # Sample from several ranks among retained source links, not just
            # the first long speech. The links are still nonrandom.
            seen=set()
            picks=list(range(min(3,len(refs))))+([len(refs)//2,len(refs)-1] if len(refs)>3 else [])
            for k in picks:
                source_id,count=refs[k]
                ref=shard["sources"][source_id];sid=ref[0]
                if sid in seen:continue
                seen.add(sid);by_sid[sid].add(label)
            ag["selected_sources"]+=len(seen)
        found=set()
        first,last=date_window(year)
        for a,b in month_ranges(first,last):
            for meeting in load_month(raw,a,b):
                for speech in meeting.get("speechRecord") or []:
                    sid=speech["speechID"];labels=by_sid.get(sid)
                    if not labels:continue
                    found.add(sid)
                    body,reason=clean_speech(speech)
                    assert not reason,(sid,reason)
                    matched=set()
                    for orig in chunks(body):
                        part=modern_spelling(orig)
                        for x,y in SURFACE_VARIANTS.items():part=part.replace(x,y)
                        if len(part)!=len(orig):continue
                        items=list(tok.engine.tokenize(part,tok.mode))
                        # Only examine surviving ID-0.5 single-token candidates.
                        blocked=set()
                        for i,item in enumerate(items):
                            pos=item.part_of_speech();n=item.normalized_form()
                            if pos[0]=="名詞" and engine.observe_for_run(item.surface(),n,pos,part[item.end():item.end()+4],part[max(0,item.begin()-4):item.begin()]):
                                blocked.add(i)
                        def hit(label,i,j):
                            a,b=items[i].begin(),items[j].end()
                            actual=orig[a:b];analyzed=part[a:b]
                            pos="+".join("/".join(t.part_of_speech()) for t in items[i:j+1])
                            ag=rows[label];ag["forms"][(actual,analyzed,pos)]+=1;matched.add(label)
                            ag["left"][part[max(0,a-3):a]]+=1
                            ag["right"][part[b:b+3]]+=1
                            # Up to two distinct evidence utterances per calendar year.
                            if sum(z["year"]==year for z in ag["samples"])<2 and not any(z["speech_id"]==sid for z in ag["samples"]):
                                ag["samples"].append({"year":year,"speech_id":sid,"url":speech.get("speechURL"),
                                    "context":orig[max(0,a-12):a]+"【"+actual+"】"+orig[b:b+12],
                                    "surface":analyzed,"pos":pos})
                        for i,item in enumerate(items):
                            if i in blocked or item.part_of_speech()[0]!="名詞":continue
                            n=item.normalized_form();pos=item.part_of_speech()
                            term=person_label(n) if pos[1:3]==("固有名詞","人名") else normalize_term(n)
                            for label in {n,term}&labels:hit(label,i,i)
                            cand=piece_form(n)
                            if not cand:continue
                            for j in range(i+1,min(i+6,len(items))):
                                other=items[j]
                                if j in blocked or not (other.part_of_speech()[0]=="名詞" or other.part_of_speech()[:2]==("接尾辞","名詞的")):break
                                p=piece_form(other.normalized_form())
                                if not p:break
                                cand+=p
                                if cand in labels:hit(cand,i,j)
                    for label in matched:
                        rows[label]["matched_sources"]+=1;rows[label]["matched_years"].add(year)
        assert found==set(by_sid),(year,len(found),len(by_sid))
        verified.append(year)
        print("ID6_CONTEXT_YEAR",year,"source_utterances",len(found),flush=True)
    result={}
    for label,ag in sorted(rows.items()):
        row={"word":label,"retained_years":sorted(ag["years"]),"matched_years":sorted(ag["matched_years"]),
             "selected_sources":ag["selected_sources"],"matched_sources":ag["matched_sources"],
             "sample_token_forms":[{"original":x,"analyzed":y,"pos":z,"sample_occurrences":n} for (x,y,z),n in ag["forms"].most_common(10)],
             "left_sample":ag["left"].most_common(24),"right_sample":ag["right"].most_common(24),"examples":ag["samples"]}
        result[label]=row
        # Keep full evidence in the artifact; logs show a distributed subset.
        ex=ag["samples"];sample=[]
        for lo,hi in ((1890,1895),(1895,1900),(1900,1905),(1905,1910)):
            group=[x for x in ex if lo<=x["year"]<hi]
            sample+=group[:1]+(group[-1:] if len(group)>1 else [])
        print("ID6_CONTEXT "+json.dumps({**row,"examples":sample,"sample_token_forms":row["sample_token_forms"][:4],
                                         "left_sample":row["left_sample"][:12],"right_sample":row["right_sample"][:12]},ensure_ascii=False),flush=True)
    out=Path("context-id6");out.mkdir()
    engine.write_json(out/"context-audit.json",{"version":engine.VERSION,"period":[1890,1909],"verified_years":verified,
        "method":"Sampled aggregate-linked source utterances, 5 link positions per year/label, skip ID-0.5 gated tokens; approximate candidate span match, not population frequency.", "rows":result})

if __name__=="__main__":main()
