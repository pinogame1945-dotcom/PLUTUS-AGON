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
宇宙戦艦ヤマト 仮面ライダー ウルトラセブン 帰ってきたウルトラマン ウルトラマンA ウルトラマンタロウ マジンガーZ キューティーハニー ゲッターロボ デビルマン ハレンチ学園 あしたのジョー 巨人の星 タイガーマスク ドラえもん ルパン三世 アタックNo.1 アタックナンバーワン ベルサイユのばら ブラックジャック ブラック・ジャック ど根性ガエル 天才バカボン サイボーグ009 サイボーグ００９ ゴルゴ13 銀河鉄道999 水戸黄門 男はつらいよ 寅さん 東映まんがまつり 石ノ森章太郎 永井豪 梶原一騎 川崎のぼる さいとうたかを ちばてつや 長谷川町子 少年ジャンプ 週刊少年ジャンプ 少女漫画 劇画 漫画雑誌 アニメ
ピンクレディー ピンク・レディー 山口百恵 桜田淳子 森昌子 沢田研二 郷ひろみ 西城秀樹 野口五郎 キャンディーズ フォークソング フォーク・ソング フォーク歌手 加藤和彦 吉田拓郎 井上陽水 さだまさし ちあきなおみ ザ・タイガース グループサウンズ グループ・サウンズ ドリフターズ いかりや長介 志村けん 加藤茶 ザ・ドリフターズ 全員集合 8時だョ 欽ちゃん 萩本欽一 黒柳徹子 徹子の部屋 クイズ番組 レコード大賞 歌番組 アイドル
王貞治 王選手 長嶋監督 長島監督 V9 Ｖ９ 広島東洋カープ 日本ハムファイターズ ロッテオリオンズ 太平洋クラブライオンズ 江夏豊 山本浩二 衣笠祥雄 掛布雅之 田淵幸一 江川卓 野球賭博 黒い霧 高見山 北の湖 輪島 貴ノ花 貴乃花 朝潮 具志堅用高 モハメド・アリ モハメッド・アリ アリ戦 新日本プロレス 全日本プロレス 青木功 尾崎将司 ゴルフ場 ゲートボール 札幌オリンピック 札幌五輪 ミュンヘン モントリオール
大阪万博 日本万国博覧会 万国博覧会 太陽の塔 岡本太郎 万博会場 未来館 月の石 アポロ アポロ11号 アポロ十一号 ニール・アームストロング 人類の進歩と調和 万国博 東京ディズニーランド 東京タワー 沖縄海洋博 海洋博覧会 海洋博 アクアポリス 沖縄返還
カップヌードル カップめん カップ麺 カップラーメン 即席めん ファストフード ハンバーガー マクドナルド ケンタッキー フライドチキン ファミリーレストラン ファミレス コンビニ コンビニエンスストア セブンイレブン セブン・イレブン ダイエー イトーヨーカドー ジャスコ オイルショック 石油ショック トイレットペーパー ティッシュ 洗剤 プラスチック 発泡スチロール 使い捨て 省エネルギー 省エネ 公害病 水俣病 イタイイタイ病 四日市ぜんそく 海洋汚染 ごみ問題 ごみ処理 分別収集
ビデオテープ ビデオカセット ビデオデッキ カセットテープ カセットレコーダー カラーテレビ テレビゲーム ゲームセンター インベーダー 電卓 ポケット電卓 電子卓上計算機 マイクロコンピューター マイクロコンピュータ マイコン パーソナルコンピューター パーソナルコンピュータ パソコン タイムシェアリング 人工知能 知識産業 情報化社会 情報社会 情報化 データバンク データベース 個人情報 プライバシー コンピューター犯罪 電算機犯罪 電子図書館 キャッシュカード ATM 現金自動支払機 自動現金支払機 自動改札 自動券売機 電子決済 キャッシュレス クレジットカード テレホンカード 自動車電話 携帯電話 ポケットベル 無線電話 衛星通信 海底ケーブル MHD発電 燃料電池 電気自動車 電気バス ハイブリッド 低公害車 電磁誘導 リニア リニアモーター 超電導 超伝導 新交通システム コンコルド 超音速旅客機 ジャンボジェット
特養 老人ホーム 高齢化社会 過疎 過密 ニュータウン 住宅ローン 核家族 共働き 育児休業 保育所 学童保育 離婚率 団地妻 マンモス校 受験戦争 学歴社会 校内暴力 いじめ 登校拒否 暴走族 深夜放送 深夜営業 深夜喫茶 歩行者天国 歩行者専用道路 自転車道 サイクリング 週休二日 週休2日 完全週休二日 有給休暇 余暇時間

ファミコン ファミリーコンピュータ ファミリーコンピューター 任天堂 インベーダーゲーム スペースインベーダー インベーダー ドンキーコング スーパーマリオ マリオブラザーズ ドラゴンクエスト ゲーム機 アーケードゲーム ビデオゲーム ゲームソフト テレビゲーム 電子ゲーム ファミコンソフト ゲームウオッチ ウォッチマン ゲームウォッチ
ガンダム 機動戦士ガンダム 超時空要塞マクロス マクロス 北斗の拳 キン肉マン キャプテン翼 Dr.スランプ ドクタースランプ アラレちゃん ドラゴンボール タッチ うる星やつら めぞん一刻 風の谷のナウシカ ナウシカ 天空の城ラピュタ ラピュタ 宮崎駿 スタジオジブリ ルパン三世 カリオストロ エースをねらえ おしん ハローキティ キティちゃん 少女コミック 鳥山明 高橋留美子 松本零士 あだち充 ガンプラ プラモデル コミックマーケット 同人誌 コミケ
松田聖子 中森明菜 近藤真彦 田原俊彦 野村義男 たのきん たのきんトリオ おニャン子クラブ 小泉今日子 薬師丸ひろ子 松任谷由実 荒井由実 松山千春 長渕剛 サザンオールスターズ 桑田佳祐 チェッカーズ 安全地帯 山下達郎 YMO イエロー・マジック・オーケストラ ビートたけし 北野武 タモリ 笑っていいとも 明石家さんま 風雲たけし城 漫才ブーム ツービート B&B 横山やすし 西川きよし 笑福亭鶴瓶 横山ノック 黒柳徹子 徹子の部屋 ザ・ベストテン ベストテン 欽ドン 欽ちゃん 欽どこ クイズダービー ひょうきん族 オレたちひょうきん族 金八先生 3年B組 三年B組 水戸黄門 おしん 太陽にほえろ 西部警察 渡哲也 石原軍団 高倉健
江川卓 江川問題 小林繁 原辰徳 中畑清 篠塚利夫 落合博満 バース 三冠王 門田博光 山本浩二 衣笠祥雄 鈴木啓示 清原和博 桑田真澄 PL学園 ＰＬ学園 荒木大輔 池田高校 やまびこ打線 甲子園 阪神タイガース 西武ライオンズ 横浜大洋ホエールズ 近鉄バファローズ 阪急ブレーブス ヤクルトスワローズ 日本ハムファイターズ ロッテオリオンズ 南海ホークス 広島東洋カープ 江夏の21球 江夏の二十一球 江夏豊 イニング ホームラン 本塁打 王監督 長島監督 長嶋監督 江川騒動 巨人・阪神 モスクワ五輪 モスクワオリンピック ロサンゼルス五輪 ロサンゼルスオリンピック 瀬古利彦 宗兄弟 山下泰裕 具志堅用高 ガッツ石松 井上康生 千代の富士 北の湖 隆の里 若嶋津 横綱 大関 カール・ルイス マラドーナ ジーコ ペレ ワールドカップ トヨタカップ
ウォークマン ウオークマン ウォークマン ステレオ カセットテープ コンパクトディスク CD ＣＤ レーザーディスク ビデオディスク VHS ベータマックス ベータ ビデオレンタル レンタルビデオ レンタルレコード 貸しレコード 貸レコード 貸しビデオ カラオケ カラオケボックス カラオケスナック テレビ通販 通信販売 宅配便 宅急便 クロネコヤマト ヤマト運輸 佐川急便 高速バス スキー場 サーフィン スケートボード 竹の子族 タケノコ族 暴走族 ローラースケート ルービックキューブ ファッション ブランド DCブランド ディスコ スポーツクラブ エアロビクス スポーツジム コインランドリー ファミコン喫茶 ビデオ喫茶 漫画喫茶 ドライブスルー ファーストフード ミスタードーナツ 吉野家 ロッテリア モスバーガー デニーズ すかいらーく 無印良品 ユニクロ 自動販売機 ファミリーマート ローソン サークルK サンクス ミニストップ 東京ディズニーランド オリエンタルランド 浦安 テーマパーク 遊園地 サンリオ つくば万博 科学万博 国際科学技術博覧会 筑波万博 未来都市 六本木 デート商法 豊田商事 霊感商法 キャッチセールス マルチ商法 パチスロ フィーバー パチンコ フィーバー機 プリペイドカード カード式電話 キャッシング サラ金 消費者金融 クレジット社会
パソコン通信 パソコン パーソナルコンピューター マイコン パソコン教室 ワープロ ワードプロセッサー ワードプロセッサ 日本語ワープロ MS-DOS ベーシック BASIC プログラム プログラマー ソフトウェア ソフトウエア ソフト産業 情報産業 コンピューターウイルス コンピュータウイルス ウイルス コンピューター犯罪 コンピュータ犯罪 ハッカー ハッキング 不正アクセス 情報漏えい 情報漏洩 データ保護 個人情報保護 プライバシー保護 暗号化 暗号 データバンク データベース テレネット キャプテンシステム CAPTAIN ニューメディア VAN INS 高度情報通信システム 光ファイバー 光回線 光通信 ビデオテックス 電子メール 電子郵便 ホームバンキング ホームショッピング 在宅勤務 在宅ワーク テレワーク テレオフィス オフィスオートメーション OA ＯＡ ファクシミリ ファクス ファックス テレホンカード ショルダーホン 自動車電話 携帯電話 ポータブル電話 ポケットベル 衛星放送 ハイビジョン CATV ケーブルテレビ 多チャンネル BS放送 文字多重放送 音声多重放送 電子新聞 電子出版 電子書籍 オンラインショッピング キャッシュレス 磁気カード ICカード ＩＣカード POS ＰＯＳ POSシステム バーコード 電子マネー 自動改札 無人店舗 無人工場 産業用ロボット 工業用ロボット ロボット産業 知能ロボット 人工知能 AI ＡＩ 第五世代コンピューター 第五世代コンピュータ 第五世代 エキスパートシステム 人工頭脳 音声認識 画像認識 自動運転 無人運転 自動翻訳 機械翻訳 光ディスク 半導体 超LSI ＬＳＩ DRAM 大規模集積回路 シリコンバレー スペースシャトル 宇宙ステーション 宇宙基地 宇宙飛行士 有人宇宙飛行 コロンビア チャレンジャー ハレー彗星 GPS ＧＰＳ 全地球測位システム ソーラーカー 電気自動車 水素自動車 電気自動車 エタノール 燃料電池 太陽エネルギー 太陽光発電 風力エネルギー 温室効果 温暖化 二酸化炭素 地球環境 酸性雨 オゾン層 フロン チェルノブイリ 遺伝子組換え 遺伝子組み換え 遺伝子操作 バイオテクノロジー 体外受精 試験管ベビー 代理母 人工授精 エイズ AIDS ＡＩＤＳ 高齢化 認知症 痴呆 介護 老人福祉 共働き 男女雇用機会均等法 男女平等 セクシュアルハラスメント セクハラ 過労死 週休二日 フレックスタイム フレックス 時短 いじめ 校内暴力 登校拒否 不登校 家庭内暴力 少子化 出生率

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
