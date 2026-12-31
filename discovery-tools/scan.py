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
漫画映画 少年マガジン 少年サンデー 月光仮面 鉄人28号 鉄人二十八号 オバケのQ太郎 オバケのＱ太郎 おそ松くん 藤子不二雄 石森章太郎 赤塚不二夫 水木しげる ゲゲゲの鬼太郎 鬼太郎 ちばてつや 横山光輝 漫画家 貸本屋 貸し本 漫画本 アニメーション 特撮 怪獣 ウルトラマン ウルトラQ ウルトラＱ 東宝 松竹 東映 東映動画
坂本九 上を向いて歩こう ザ・ピーナッツ 植木等 ハナ肇 クレージーキャッツ ビートルズ ビートルス ビートルズ来日 ジャズ ロカビリー 青春映画 加山雄三 石原裕次郎 吉永小百合 渥美清 三島由紀夫 川端康成 大島渚 黒部の太陽 テレビドラマ テレビ映画 コマーシャル 視聴率 放送禁止 スポンサー
大鵬 柏戸 栃ノ海 大相撲 ファイティング原田 ジャイアント馬場 アントニオ猪木 王選手 長島選手 長嶋選手 金田投手 張本勲 野村克也 村山実 藤田元司 村田兆治 権藤博 沢村賞 セ・リーグ パ・リーグ 日本シリーズ ナイター サッカー 女子バレー 東洋の魔女 マラソン 円谷幸吉 アベベ 重量挙げ 柔道 体操競技 聖火 東京オリンピック 東京五輪 国立競技場 選手村 武道館
インスタントラーメン 即席ラーメン 即席めん 即席麺 チキンラーメン インスタント食品 インスタントコーヒー カラーテレビ 三種の神器 電気冷蔵庫 電気洗濯機 電子レンジ クーラー エアコン エスカレーター 自動販売機 自動車免許 マイカー 団地 公団住宅 商店街 百貨店 デパート スーパーマーケット スーパーマーケット コンビニエンス レジャー レジャーブーム 余暇 観光旅行 海外旅行 新婚旅行 ボウリング ボーリング場 ドライブイン 新幹線 超特急 モノレール リニアモーターカー 高速道路 首都高速
スペースシャトル 宇宙開発 宇宙飛行士 人工惑星 月面着陸 月旅行 月ロケット 火星 ロボット 電子計算 電算機 コンピューター コンピュータ 情報処理 データ通信 オンライン 自動翻訳 機械翻訳 テレビ会議 テレタイプ テレビ放送 通信衛星 衛星放送 気象衛星 トランジスタ 半導体 集積回路 レーザー 光通信 原子力機関車 原子力自動車 核融合 熱核融合 海水淡水化 海洋開発 海底資源 海底都市 人工臓器 心臓移植 人工心臓 人工腎臓 人工透析 人工授精 人口爆発 食糧危機 大気汚染 光化学スモッグ 騒音公害 廃棄物 リサイクル 石油危機 交通事故 交通戦争 スモッグ 環境汚染 原子力潜水艦 電子投票 選挙放送 テレビ討論 サマータイム 老人医療 年金生活者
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
                    excerpt=body[max(0,i-200):min(len(body),i+len(t)+350)].strip()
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
