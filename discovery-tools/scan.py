"""Exact literal candidate scan of pinned raw meeting archives; no NDL requests."""
import argparse, calendar, gzip, json, re, unicodedata
from collections import defaultdict, Counter
from pathlib import Path
import ahocorasick

TERMS = """
漫画 マンガ 紙芝居 貸本 手塚治虫 鉄腕アトム サザエさん のらくろ 少年倶楽部 少年クラブ 少年画報 ゴジラ 美空ひばり 笠置シヅ子 並木路子 古川ロッパ エノケン 黒澤明 黒沢明 三船敏郎 高峰秀子 小津安二郎 チャップリン ディズニー ミッキーマウス 宝塚歌劇 宝塚 映画館 映画 レコード 歌謡曲 流行歌 紅白歌合戦 芸能人
プロ野球 読売巨人軍 巨人軍 ジャイアンツ 阪神タイガース タイガース 国鉄スワローズ スワローズ 西鉄ライオンズ 南海ホークス 広島カープ 中日ドラゴンズ 毎日オリオンズ 大洋ホエールズ 東急フライヤーズ 川上哲治 沢村栄治 別所毅彦 金田正一 稲尾和久 大下弘 藤村富美男 長嶋茂雄 長島茂雄 王貞治 青田昇 双葉山 栃錦 若乃花 羽黒山 千代の山 力道山 木村政彦 プロレス プロレスリング 白井義男 古橋広之進 橋爪四郎 オリンピック ヘルシンキ 国立競技場 甲子園 高校野球 野球場 野球協約 卓球
パチンコ パチンコ屋 玉突 マージャン 麻雀 競輪 競馬 競艇 ダンスホール クリスマス サンタクロース お年玉 年賀はがき 年賀葉書 チョコレート 人造米 バナナ カレー アイスクリーム ラーメン 寿司 冷蔵庫 洗濯機 電気釜 電気掃除機 温泉 魔法瓶 牛乳 玩具 コーヒー ビール 動物園 上野動物園 インディラ パンダ サーカス 遊園地 花火
テレビジョン 街頭テレビ テレビ電話 電気自動車 充電技術者 人工衛星 太陽電池 太陽熱 電子頭脳 電子計算機 電子計算器 電気計算機 自動計算機 電子工学 オートメーション 自動化 ロボット 原子力発電 太陽光 原子力船 宇宙旅行 月世界 空飛ぶ円盤 飛行円盤 人工降雨 人工雨 風力発電 地熱発電 地震予知 津波予報 放射性廃棄物 人口減少 高齢化 少子化 合成食品 南極観測 ペンシルロケット ロケット
""".split()
TERMS = sorted(set(unicodedata.normalize("NFKC",w) for w in TERMS))
def tidy(s): return unicodedata.normalize("NFKC",s).replace("\u3000"," ")
def search(year, root, expected):
    aut=ahocorasick.Automaton()
    for term in TERMS: aut.add_word(term,term)
    aut.make_automaton()
    results={t:{"mentions":0,"speeches":0,"examples":[]} for t in TERMS}
    all_records=0; eligible=0; meetings=0; seen=set()
    files=sorted(root.rglob("*.json.gz"))
    assert len(files)==12 and {f.name for f in files}=={f"{year}-{i:02}.json.gz" for i in range(1,13)},[str(f) for f in files]
    for f in files:
        d=json.loads(gzip.open(f,"rt",encoding="utf-8").read())
        month=int(f.name[5:7])
        assert d["format"]==1 and d["from"]==f"{year}-{month:02}-01" and d["until"]==f"{year}-{month:02}-{calendar.monthrange(year,month)[1]:02}" and d["count"]==len(d["meetings"])
        for m in d["meetings"]:
            mid=m["issueID"];assert mid not in seen and m["date"].startswith(f"{year}-{month:02}-")
            seen.add(mid);meetings+=1
            for s in m.get("speechRecord") or []:
                all_records+=1
                speaker=s.get("speaker")
                if not speaker or speaker=="会議録情報" or s.get("speechOrder") in (0,"0"):continue
                body=tidy(s.get("speech") or "")
                if not body.strip():continue
                eligible+=1
                # Remove metadata-like speaker heading if separated from speech by whitespace.
                body=re.sub(r"^\s*○[^\n]{1,90}?[ \t]{1,}","",body,count=1)
                hits=defaultdict(list)
                for end,t in aut.iter(body):hits[t].append(end-len(t)+1)
                for t,positions in hits.items():
                    x=results[t];x["mentions"]+=len(positions);x["speeches"]+=1
                    # At most one example per meeting; prefer clear context and future-oriented claims.
                    candidates=x["examples"]
                    if any(e["meeting_id"]==mid for e in candidates):continue
                    i=max(positions,key=lambda p:sum(k in body[max(0,p-140):p+200] for k in ("将来","今後","問題","考え","必要","可能","予想","普及","発展","懸念","危険","見通し")))
                    # Fingerprinted direct speech references; normalized context is for editorial search only.
                    excerpt=body[max(0,i-135):min(len(body),i+len(t)+200)].strip()
                    score=min(len(body),900)/900+sum(k in excerpt for k in ("将来","今後","問題","考え","必要","可能","予想","普及","発展","懸念","危険","見通し"))
                    if len(candidates)>=4 and score<=min(e["score"] for e in candidates):continue
                    sid=str(s.get("speechID",""))
                    assert sid.startswith(mid) and re.fullmatch(r"[A-Za-z0-9]+_[0-9]+",sid),(mid,sid)
                    url=s.get("speechURL") or f"https://kokkai.ndl.go.jp/simple/txt/{mid}/{s['speechOrder']}"
                    candidates.append({"date":m["date"],"house":m.get("nameOfHouse"),"meeting":m.get("nameOfMeeting"),"meeting_id":mid,"session":m.get("session"),"issue":m.get("issue"),"speaker":speaker,"speech_id":sid,"url":url,"context":excerpt,"score":score})
                    candidates.sort(key=lambda a:-a["score"]);del candidates[4:]
    assert all_records==expected["speech_records"],(year,all_records,expected["speech_records"])
    assert meetings==expected["meetings"],(year,meetings,expected["meetings"])
    for r in results.values():
        for e in r["examples"]:e.pop("score")
    return {"year":year,"raw_artifact_id":expected["source_snapshot"]["raw_artifact_id"],"records":all_records,"meetings":meetings,"eligible_records":eligible,"terms":len(TERMS),"method":"NFKC literal substrings in speaker records; excludes meeting metadata and leading speaker heading; overlapping different terms; not v6 token counts","results":{t:r for t,r in results.items() if r["mentions"]}}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--year",type=int,required=True);p.add_argument("--raw",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();idx=json.loads(Path("preview-site/data/index.json").read_text());expected=next(x for x in idx["annual"] if x["year"]==a.year)
    result=search(a.year,a.raw,expected)
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
    print("DISCOVERY_SCAN_OK",a.year,result["records"],result["meetings"],result["terms"],len(result["results"]),flush=True)
