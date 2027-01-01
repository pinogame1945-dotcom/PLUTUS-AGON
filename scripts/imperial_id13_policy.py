"""ID-0.13.0 — audit all 5,800 ID-0.12.0 feature ranking slots.

Conservative display-only exclusions, grammar-shaped kana checks, source-
attested particle homograph gating, and one-to-one historical script mapping.
Source data, speaker metadata and prior source-attested literal rescue remain.
"""
from pathlib import Path
import re
import imperial_id12_policy as previous
from imperial_runner import replace_once

VERSION="ID-0.13.0"
CONTEXT_AUDIT_RUN=previous.CONTEXT_AUDIT_RUN
RANK_REVIEW_SNAPSHOT="d91dcc8b474f6944917ac495a97b0198a0d26787"
BLOCKED=previous.BLOCKED
OBSERVED=previous.OBSERVED
ID3_RANK_ONLY=previous.ID3_RANK_ONLY
ID4_RANK_ONLY=previous.ID4_RANK_ONLY
ID5_RANK_ONLY=previous.ID5_RANK_ONLY
ID6_RANK_ONLY=previous.ID6_RANK_ONLY
ID7_RANK_ONLY=previous.ID7_RANK_ONLY
ID8_RANK_ONLY=previous.ID8_RANK_ONLY
ID9_RANK_ONLY=previous.ID9_RANK_ONLY
ID10_RANK_ONLY=previous.ID10_RANK_ONLY
ID11_RANK_ONLY=previous.ID11_RANK_ONLY
ID12_RANK_ONLY=previous.ID12_RANK_ONLY
LITERAL_VARIANTS=previous.LITERAL_VARIANTS
LITERAL_TERMS=previous.LITERAL_TERMS
REPLACED_LABELS=previous.REPLACED_LABELS
ID13_RANK_ONLY=frozenset(["さく","せり","アナタノ","アルトキハ","イタシマス","イテノ","イテモ","イニ","イマシタ","イマシタガ","イマシテ","イマスカ","イマスカラ","イマスガ","イマスケレドモ","イマセウカ","イマセヌ","ウシテ","ウテ","ガナケレバ","キニ","キマシ","クテ","クベカラザル","コトニナッテ居","ゴザイマセヌカ","サウスルト","サルモ参照ノタメ","サルモ參照ノタメ","シイト","シウ","シクハ","シタルトキハ","シタルモノ","シマシ","シマスカ","スコトヲ","スヘキ","スヘキモノト","スヘキモノト議決","スヘシ","スルヲ","セス","セズト","セム","セン","ソコニ","タバコハ","ツテハ","ツテモ","テテ","テ議院法","デアッテ","デアリマスルガ","デゴザイマスカ","デゴザイマスカラ","デスカ","ナシト","ナシト呼","ナスッテ","ナッテ","ナルトキハ","ナルモノハ","ナレバ","ニテ","ニナツ","ヌト","ノウ","ノコトニ","ノコトニ付","ノコトハ","ノタメ","ノテ","ノモノ","ノヤウナ","ハアリマセヌカ","ハタバコ","ハッテ","ハラズ","ハ原案","ハ台湾","ハ採択","ハ朗読","ハ朝鮮","ハ本法","ハ海軍","ハ破産","ハ禁固","ハ船舶","ハ議院","ハ選挙","ハ銀行","ハ震災","ヒシタイト","ヒシテ","フノデアリマスガ","ヘシ","ヘデ","ヘノ","ヘヲ","ベク","ベテ","ホド","マア","マイ","ママ","マリ","ミハ","ムデ","ムヲ","メマ","メマス","メマスカラ","ヤハリ","ユル","ヨリ","ラハ","リタイト","リテ","リマセウ","ルダケ","ルノデアリマ","ルヤウナ","ル鉄道","ル銀行","レカラ","レデ","レヲ","ヲテ","ンコデ","ンレカラ","ンレデ","一夜","一石","万九千","三十五","三十四","不足蛾","事件蛾","二十八","五十町","付マシテハ","付託スヘキ","代理蛾","会社ハ","会社蛾","余ホド","來年","信託会社蛾","修正ハ","債権者蛾","元年","全権蛾","公債蛾","内務大臣ハ","内務大臣蛾","内閣諸公","利亜","前年","前条","前項","動議ハ","千余","厚生省蛾","参リタイト","参千","参拾","参照ノタメ","参百","參リタイト","參千","參拾","參照ノタメ","參百","可トスル","可決アランコトヲ","号同","合同蛾","同上","同人","同意ハ","同意蛾","同所","同条","同県","商法ハ","営団蛾","四十四","国家蛾","国立銀行蛾","地平","壹万","壹円","大字","天皇ハ","失業者蛾","委譲蛾","学徒蛾","学校蛾","居ル次第","巳ムヲ得","市会蛾","市場蛾","帶主","平民農","弁護士ハ","当局者ハ","当年","後見人蛾","志望者蛾","戦争蛾","戶主蛾","戸主蛾","手形蛾","拍手起","拘ハラズ","持ちノテ","採択スヘキモノト議決","政権蛾","政治能力蛾","日本銀行蛾","映画蛾","映畫蛾","昨夜","木炭蛾","本党","本君","本年","本条","本案","本案ハ","本法","本省","村大字","東亜戦争蛾","査定案蛾","検事蛾","檢事蛾","止めムヲ得","正金銀行蛾","段々","民農","決定イタシマシタ","法案蛾","減税蛾","渡し良","為スコトヲ","物価蛾","現行","理士","申シマスカ","番地","番地平民","番地平民農","番屋敷","異議ガナケレバ","異議ハアリマセヌカ","発送電会社蛾","発電所蛾","白川蛾","盡業","石炭蛾","破産者蛾","種々","立金","笑声起","管理者蛾","管財人蛾","米ノ","米国蛾","組合蛾","経サルモ参照","経サルモ參照","統制会蛾","線路ハ","翼賛会蛾","考ヘヲ","能力蛾","良瀨川","號同","蚕会社蛾","蠶会社蛾","裁判所ハ","裁判所蛾","製鉄所蛾","要旨ハ","記載","請願ハ","請願者ハ","諸公","議会蛾","議案ハ","議決せり依","財団蛾","貯蓄銀行蛾","貳万","貳円","貳千","貳拾","貳百","質屋蛾","軍事上ノ","軍人蛾","転手","轉手","辯護人蛾","農会蛾","農工銀行蛾","送付候","週間","運転資","運轉資","選挙権蛾","郞君演壇","郞外","郡制蛾","郡役所蛾","郡長蛾","鉄道蛾","銀行ハ","銀行蛾","開墾蛾","陪審員蛾","隠料","隱料","電力蛾","電気蛾","頂キタイト","項中","順序","願ヒタイト","養蚕家蛾","養蠶家蛾","高等学校蛾"])
ORTHOGRAPHY={"戶":"戸","說":"説","屆":"届","兩":"両","賣":"売","雜":"雑","奧":"奥","沒":"没","繼":"継","龜":"亀","參":"参","隱":"隠","臺":"台","檢":"検","繩":"縄","從":"従","專":"専","僞":"偽","燒":"焼","氣":"気","勸":"勧","脫":"脱","擔":"担","效":"効","穩":"穏","隨":"随","徵":"徴","戾":"戻","假":"仮","靑":"青","將":"将","拂":"払","卽":"即","鹽":"塩","蠶":"蚕","麥":"麦","剩":"剰","驅":"駆","歐":"欧","灣":"湾","齒":"歯","轉":"転","壓":"圧","號":"号","獵":"猟","强":"強","亂":"乱","肅":"粛","斷":"断","劑":"剤","獸":"獣","飮":"飲","陷":"陥","步":"歩","絲":"糸","畫":"画","鍊":"錬","纖":"繊","搜":"捜","攪":"撹","藥":"薬","與":"与","缺":"欠"}
SURFACE_VARIANTS={"辯護人":"弁護人","辯理士":"弁理士","德島":"徳島","横濱":"横浜","八幡濱":"八幡浜","良瀨川":"良瀬川","共栄圈":"共栄圏","圈内":"圏内"}
PROTECTED_REVIEW=frozenset(["タバコ","ビール","ペスト","マッチ","トロール","ドイツ","モルヒネ","アメリカ","パリ","ワシントン","ガス","ローマ","バラック","ロシア","キリスト","ビル","ブローカー","ロンドン","セメント","カルテル","インド","バター","バス","アルコール","スクラップ","パルプ","アルミニウム","インフレ","チエック","アイヌ","クリスマス","ガスマスク","マスク","デモ行進","ストライキ","蛾","蚕蛾","毒蛾","雄蛾","雌蛾","養蚕","蚕","害虫","普通選挙","読会","建議","請願","二級","体位","西伯利","宗教","大東亜","軍需","食糧","銀行","会社","戦争"])
SEARCH_WATCH=previous.SEARCH_WATCH|ID13_RANK_ONLY|PROTECTED_REVIEW|frozenset(["齒科","歯科","檢察","検察","專賣","専売","擔保","担保","靑年","青年","映畫","映画","世帯主","弁理士","運転資本","積立金","無尽業","蛾","蚕蛾","クリスマス","チエック","タバコ","ニ級","西伯利"])
serialize_counter=previous.serialize_counter
write_json=previous.write_json
literal_counts=previous.literal_counts
apply_literal_counts=previous.apply_literal_counts

# Avoid suffix-only matching: クリスマス is not a verb and マスク is not a
# sentence fragment. Only grammatical stems + explicit inflections, or
# function-word sequences, qualify. Full kana alone is never disqualifying.
KANA_AUX=re.compile(r"^(?:(?:イ|リ|シ|アリ|イタシ|ゴザイ|御座イ|デゴザイ|デアリ|オリ|居リ|ナリ|申シ)?(?:マス|マシタ|マシテ|マセヌ|マセウ|マショウ|マセン|マシヨウ)(?:ガ|カ|カラ|ケレドモ|ケレド|ケド|ノデ|ト|トカ|ハ|ル)?|(?:デアリ|デゴザイ|ゴザイ|アリ)(?:マ|マス|マシタ|マシテ|マセヌ|マセン|マセウ)(?:ガ|カ|カラ|ケレドモ|ル)?|ス[ヘベ](?:キ|シ)(?:モノト|コト|ト|モノ|場合)?|(?:ノ|ニ|ヲ|ハ|ガ|ト)(?:コト|モノ|タメ|ヤウ|ヨウ|ノデ)(?:ハ|ヲ|ニ|ガ|ノ|ト|カラ|ナ)?|(?:ツ|ッ)テ(?:ハ|モ|カラ|ノ)|(?:ナ|デア)レバ|(?:イ|ウ|ク|シ|リ|ナ|ル|レ|ロ|タ|テ|メ)テハ)$")
NUMERAL=re.compile(r"^[〇零一二三四五六七八九十百千万億壱弐参壹貳參拾廿卅卌]{2,}$")
INSECT_CONTEXT=re.compile(r"(?:昆虫|害虫|蚕|蠶|蛾|幼虫|成虫|虫|害蟲|昆蟲|蝶)")
LEFT_WORD=re.compile(r"[\u3400-\u9fff々]$")

def extra_display_stop(w):
    if w in PROTECTED_REVIEW:return False
    return w in ID13_RANK_ONLY or bool(NUMERAL.fullmatch(w) or KANA_AUX.fullmatch(w))

def false_particle(surface,label,pos,following="",preceding=""):
    # The audited raw records have 銀行ガ/會社ガ/戰爭ガ etc, not 蛾.
    # Never block the actual kanji 蛾 or a kana insect name in insect context.
    # Requiring a word immediately to the left also protects an isolated ガ.
    return (label=="蛾" and surface in ("ガ","が") and pos and pos[0]=="名詞"
            and bool(LEFT_WORD.search(preceding))
            and not INSECT_CONTEXT.search(preceding+following))

def observe_for_run(surface,label,pos,following="",preceding=""):
    if previous.observe_for_run(surface,label,pos,following,preceding):return True
    if false_particle(surface,label,pos,following,preceding):
        BLOCKED[(label,surface,"/".join(pos))]+=1
        OBSERVED[(label,surface,"/".join(pos))]+=1
        return True
    return False

def stage_code(base:Path,target:Path,version:str):
    assert version==VERSION
    previous.stage_code(base,target,previous.VERSION)
    p=target/"trends_normalize.py"
    s=replace_once(p.read_text(encoding="utf-8"),"ANALYSIS_REVISION = 'ID-0.12.0'","ANALYSIS_REVISION = 'ID-0.13.0'")
    s+="\n# ID-0.13.0 source-preserving analysis glyph equivalents\nORTHOGRAPHY.update(str.maketrans("+repr(ORTHOGRAPHY)+"))\nSURFACE_VARIANTS.update("+repr(SURFACE_VARIANTS)+")\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_metrics.py"
    s=replace_once(p.read_text(encoding="utf-8"),"from imperial_id7_policy import observe_for_run","from imperial_id13_policy import observe_for_run")
    p.write_text(s,encoding="utf-8")
    p=target/"trends_stopwords.py"
    s=p.read_text(encoding="utf-8")
    s+="\n# ID-0.13.0 display-only, preserving the search vocabulary\nfrom imperial_id13_policy import ID13_RANK_ONLY, extra_display_stop\nDISPLAY_ONLY_STOP = DISPLAY_ONLY_STOP | ID13_RANK_ONLY\nDISPLAY_RANKING_STOP = RANKING_STOP | DISPLAY_ONLY_STOP\ndef display_rankable(word):\n    return rankable(word) and word not in DISPLAY_ONLY_STOP and not extra_display_stop(word)\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_public.py"
    s=replace_once(p.read_text(encoding="utf-8"),"from trends_stopwords import display_rankable, DISPLAY_RANKING_STOP","from trends_stopwords import display_rankable, DISPLAY_RANKING_STOP\nfrom imperial_id13_policy import extra_display_stop")
    s=replace_once(s,'"ranking_excluded_labels":sorted(DISPLAY_RANKING_STOP),','"ranking_excluded_labels":sorted(DISPLAY_RANKING_STOP | {w for w in words if extra_display_stop(w)}),\n        "id13_dynamic_excluded_labels":sorted(w for w in words if extra_display_stop(w) and w not in DISPLAY_RANKING_STOP),')
    p.write_text(s,encoding="utf-8")
    p=target/"benchmark_trends_metrics.py"
    s=p.read_text(encoding="utf-8").replace("帝国議会独立研究 ID-0.12.0","帝国議会独立研究 ID-0.13.0")
    s=replace_once(s,'    detail={"version":1,','    report["method"]+=" ID-0.13.0は全58年特徴語5800件の語彙レビューを反映。定型句・助詞・語断片・数詞の完全一致と限定的文法パターンを表示順位から除外。ガを蛾と誤認した名詞は原文表層形と前後文脈の条件によって候補生成を分断し、実際の蛾は保護。確認された旧字体を分析用テキストで統一し、分母の変化を測定する。原典と発言者情報は改変しない。"\n    detail={"version":1,')
    p.write_text(s,encoding="utf-8")

def self_test():
    previous.self_test()
    assert not ID13_RANK_ONLY & PROTECTED_REVIEW,(ID13_RANK_ONLY & PROTECTED_REVIEW)
    assert all(not extra_display_stop(w) for w in PROTECTED_REVIEW)
    assert all(extra_display_stop(w) for w in ("イマスガ","イマシテ","ヘヲ","シウ","マリ","スヘキモノト","前項","銀行蛾","会社蛾","番地平民農","貳拾","二十三","ゴザイマセヌカ","デアリマスガ"))
    for left,right in (("普通銀行","負ウ"),("会社","正当"),("戦争","終ル")):
        assert false_particle("ガ","蛾",("名詞",),right,left)
    assert not false_particle("蛾","蛾",("名詞",),"飛来","桑")
    assert not false_particle("ガ","蛾",("名詞",),"ノ幼虫","蚕")
    assert not false_particle("ガ","蛾",("名詞",),"ノ仲間","")
    assert not false_particle("ガ","ガス",("名詞",),"管","都市")
    assert "齒科・檢察・專賣・擔保・靑年・映畫".translate(str.maketrans(ORTHOGRAPHY))=="歯科・検察・専売・担保・青年・映画"
    BLOCKED.clear();OBSERVED.clear()

if __name__=="__main__":self_test()
