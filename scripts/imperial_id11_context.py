#!/usr/bin/env python3
"""Source-linked audit across 1933, 1939 and 1940–1947, using frozen ID-0.10.0 tokenizer.
Selected contexts and form/neighbor counts are diagnostic samples, not random
population estimates. Retain source-linked evidence separately from rankings.
"""
import json,sys,tempfile,hashlib,re
from pathlib import Path
from collections import Counter,defaultdict
import imperial_id10_policy as engine

TARGETS=set("""
キナ ノヤウニ スガ ヤウニ ソレ シマスト マスガ キマ 榮 栄 寧 增産 増産 東亞 東亜
大東亞 大東亜 亞米利加 亜米利加 榮養 栄養 榮譽 栄誉 榮典 栄典
対シマシテハ タバコ 為替 為替え 為替相場 外国為替 為替管理 為替管理法 為替差益
食糧 配給 憲法 憲法改正 日本国憲法 農地改革 労働基準法 教育基本法 地方自治法
軍需 終戦 復興 復員 引揚者 疎開 翼賛 大政翼賛会
""".split())

def read(p):return json.loads(p.read_text(encoding="utf-8"))

def main():
    repo=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="id11-audit-code-") as d:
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
    from trends_normalize import modern_spelling,SURFACE_VARIANTS,ORTHOGRAPHY
    report=read(Path("comparison/review.json"))
    assert report["version"]==engine.VERSION
    TARGETS.update(r["word"] for r in report["review_candidates"])
    TARGETS.update(report["single_han_review_years"])
    prior=read(Path("comparison-integrated/comparison.json"))
    assert prior["versions"][-1]==engine.VERSION
    TARGETS.update(r["word"] for r in prior["new_review_candidates"])
    for row in prior["years"]:
        TARGETS.update(r["word"] for r in row.get("single_han_after",[]))
    tok=SudachiTerms()
    rows=defaultdict(lambda:{"forms":Counter(),"left":Counter(),"right":Counter(),"samples":[],
                              "selected_sources":0,"matched_sources":0,"years":set(),"matched_years":set()})
    verified=[]
    literal={};coverage={};forex_token_transitions=Counter();forex_skipped=0;forex_covered=0;forex_index={}
    old_orthography={k:v for k,v in ORTHOGRAPHY.items() if k not in map(ord,engine.ORTHOGRAPHY.keys())}
    literal_targets={y:("亞","亜","増","增","榮","栄","寧","東亞","東亜","大東亞","大東亜","增産","増産","榮養","栄養","榮譽","栄誉","榮典","栄典","爲替","為替","爲替相場","為替相場","外國爲替","外国為替") for y in (1933,1939,1940,1941,1942,1943,1944,1945,1946,1947)}
    def spell(text,chartable):
        result=text.translate(chartable)
        for x,y in SURFACE_VARIANTS.items():result=result.replace(x,y)
        return result
    def token_span(items,start,end):
        return " + ".join(f"{t.surface()}|{t.normalized_form()}|{t.part_of_speech()[0]}[{t.begin()-start}:{t.end()-start}]" for t in items if t.begin()<end and t.end()>start) or "(none)"
    for year in (1933,1939,*range(1940,1948)):
        raw=Path("raw")/({1944:"1944"}.get(year,f"imperial-diet-raw-{year}-full"))
        m=verify_existing(raw,year)
        norm=Path("norm")/f"imperial-diet-id-0.10.0-year-{year}"
        a=read(norm/"year-audit.json")
        assert a["year"]==year and a["version"]==engine.VERSION and a["speech_records"]==m["speech_records"]
        assert a["provenance"]["rules_blob"]=="2f359adf95ba105902111c0226979802428b8c17"
        assert a["provenance"]["source_manifest_sha256"]==hashlib.sha256((raw/"manifest.json").read_bytes()).hexdigest()
        coverage[str(year)]={"meetings":m["meetings"],"speech_records":m["speech_records"],"months":m["months"]}
        public=norm/"public";idx=read(public/"index.json");word_index=read(public/"words/index.json")
        if year==1933:
            old_idx=read(Path("norm-old1933/public/words/index.json"))
            forex_index={"before":{r[0]:r[1] for r in old_idx if re.search(r"為替|爲替",r[0])},"after":{r[0]:r[1] for r in word_index if re.search(r"為替|爲替",r[0])}}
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
        found=set();character_counts=Counter()
        first,last=date_window(year)
        for a,b in month_ranges(first,last):
            for meeting in load_month(raw,a,b):
                for speech in meeting.get("speechRecord") or []:
                    sid=speech["speechID"];labels=by_sid.get(sid)
                    if year in literal_targets:
                        cb,cr=clean_speech(speech)
                        if not cr:
                            for key in literal_targets[year]:character_counts[key]+=cb.count(key)
                    if year==1933 and not cr and ("爲替" in cb or "為替" in cb):
                        for orig_fx in chunks(cb):
                            positions=[m.start() for m in re.finditer(r"爲替|為替",orig_fx)]
                            if not positions:continue
                            before=spell(orig_fx,old_orthography);after=spell(orig_fx,ORTHOGRAPHY)
                            if not (len(before)==len(after)==len(orig_fx)):
                                forex_skipped+=len(positions);continue
                            bt=list(tok.engine.tokenize(before,tok.mode));at=list(tok.engine.tokenize(after,tok.mode))
                            for start in positions:
                                forex_token_transitions[(token_span(bt,start,start+2),token_span(at,start,start+2))]+=1
                                forex_covered+=1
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
                        # Only examine surviving ID-0.10 single-token candidates.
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
        if year in literal_targets:
            literal[str(year)]=dict(character_counts)
            print("ID11_LITERAL "+json.dumps({"year":year,"counts":literal[str(year)]},ensure_ascii=False),flush=True)
        verified.append(year)
        print("ID11_CONTEXT_YEAR",year,"source_utterances",len(found),flush=True)
    result={}
    for label,ag in sorted(rows.items()):
        row={"word":label,"retained_years":sorted(ag["years"]),"matched_years":sorted(ag["matched_years"]),
             "selected_sources":ag["selected_sources"],"matched_sources":ag["matched_sources"],
             "sample_token_forms":[{"original":x,"analyzed":y,"pos":z,"sample_occurrences":n} for (x,y,z),n in ag["forms"].most_common(10)],
             "left_sample":ag["left"].most_common(24),"right_sample":ag["right"].most_common(24),"examples":ag["samples"]}
        result[label]=row
        # Keep full evidence in the artifact; logs show a distributed subset.
        ex=ag["samples"];sample=[]
        for lo,hi in ((1933,1940),(1940,1944),(1944,1948)):
            group=[x for x in ex if lo<=x["year"]<hi]
            sample+=group[:1]+(group[-1:] if len(group)>1 else [])
        print("ID11_CONTEXT "+json.dumps({**row,"examples":sample,"sample_token_forms":row["sample_token_forms"][:4],
                                         "left_sample":row["left_sample"][:12],"right_sample":row["right_sample"][:12]},ensure_ascii=False),flush=True)
    print("ID11_COVERAGE "+json.dumps(coverage,ensure_ascii=False),flush=True)
    forex={"year":1933,"matched_occurrences":forex_covered,"skipped_length_changes":forex_skipped,"literal_total":literal["1933"]["爲替"]+literal["1933"]["為替"],"transitions":[{"before":b,"after":a,"count":n} for (b,a),n in forex_token_transitions.most_common()],"index":forex_index,"note":"Raw literal occurrences and overlapping index phrases are different measures; token transitions explain segmentation but are not an additive count reconciliation."}
    print("ID11_FOREX "+json.dumps({**forex,"transitions":forex["transitions"][:30]},ensure_ascii=False),flush=True)
    out=Path("context-id11");out.mkdir()
    engine.write_json(out/"context-audit.json",{"version":engine.VERSION,"period":[1933,1947],"verified_years":verified,
        "method":"Sampled aggregate-linked source utterances, 5 link positions per year/label, skip ID-0.10 gated tokens; approximate candidate span match, not population frequency.", "literal_context_checks":literal,"coverage":coverage,"forex":forex,"rows":result})

if __name__=="__main__":main()
