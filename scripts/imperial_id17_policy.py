"""ID-0.17.0: extended top-200 review; exact display-only stops and source-attested full terms."""
from collections import Counter
from itertools import product
from pathlib import Path
import re
import imperial_id16_policy as base16
from imperial_id16_policy import *
from imperial_runner import replace_once

VERSION="ID-0.17.0"
BASE16_BLOB="da942cb60c77355c405196d843c0089b680b6a7b"
REVIEW_RUN=53150142222
REVIEWED17=frozenset("""せり依テ は行政 アナタハ アラムコトヲ アランコトヲ アランコトヲ希望 イタシ イタシテ イナル カラウト カラシテ カラ云 ガアッテ ガゴザイマス ガナイヤウデアリマスカラ キマスガ キマスル クトモ クハ クヘシ ク議場 ケノ ケレドモ ゲマシタヤウニ ゲヲ コトト サウデス サセマス サッテ サリナガラ サレハ サレル サンノ シイガ シウゴザイマス シウゴザイマスカ シカラウト シキヲ シキヲ得 シタイ シタト シタリ シテアル シマスルト シヤウト スコトヲ得 スヘキモノト議決せり スヘキモノト議決致 スベキ事項 スルコトト スルコトニ スルコトニ決 スルコトニ決定 スルコトハ スルトキ スルトキハ スルトコロノ スルモノトス ズシテ ズベキ ズルト ズルノデアリマス セサル セテ セノ セハ セラレタシト セラレタリ セラレタル セラレマシタ セラレムコトヲ タニ タノデアリマス タルヤ ダカラ ダケノ ダケハ チニ チマシテ ッタノデアリマス ッタノデアル ッタヤウナ ツタト テアリマス テ動議 デアッタノデアリマス デアルカ デアルカラ デス デハナイ トアル トキニ トコロガ トス トモ ナイモ ナカ ナドハ ナリト ナリトス ナルヲ ニテハ ニナッ ニナッタ ニナツタ ニナリマス ニノ ネノ ノコトデ ノデ ノデスカ ノヤリ ハゴザイマセヌカ ハセテ ハヤハリ ハユル ハ主務 ハ修正 ハ先刻 ハ公債 ハ刑法 ハ南方 ハ参考 ハ商法 ハ地租 ハ増税 ハ天皇 ハ憲法 ハ戦時 ハ採択スヘキモノト ハ日本銀行 ハ東北 ハ検事 ハ民法 ハ満洲 ハ漁業 ハ為替 ハ物価 ハ現行 ハ相当 ハ石炭 ハ社債 ハ裁判 ハ裁判所 ハ訴訟 ハ調停 ハ負債 ハ負債整理 ハ貴族 ハ賛成 ハ軍需 ハ道路 ハ開墾 ハ関税 ハ電話 ハ願意 バナラヌ バナラヌト バヌ ヒニ ヒマスカ ヒヲ フカラ フコトヲ得 フニ フノデゴザイマス フノデスガ フヘシ ヘガ ヘニナッテ ヘニナツテ居 ヘハ ヘマシテ ヘマスル ページ段行 マスルト マッテ マテ マデノ マデハ ミガ ミマシテ ムル ムルトキハ ムル所 モット モナク モノノ ヤッテ ヨリシテ ラカ ラス ラト ラヌ ラバ リデゴザイマス ルカラ ルコトト ルトコロノ ルノデア ルノデアリマシテ ルノデアリマスガ ルノデアル ルベシト ルホド ルモノデアリマス ルヤウナ次第 ル建議 ル建議案 レガ レニ ヱテ ヲオ ヲナシ ヲバ ヲヤッテ ンテ ンレヲ 一段 予算ハ 事柄ハ 云ウテ 云ッタヤウナ 人民ハ 仰セノ 仰セノ通り 何程 依クテ 依リマスレバ 保険ハ 俸給ハ 処セラレタル 判事ハ 勧業銀行ハ 参リタイ 取引所ハ 受ケタル 同上兵庫県 否ヤト 土地ハ 地租ハ 外国米ノ 大蔵大臣ハ 学校ハ 尋ネシマスガ 尋ネニ 尋ネハ 少々 屬スルモノ 市長ハ 年々 幾分 建議案ハ 建議案外 弁明ハ 得タル 御承知ノヤウニ 御許シヲ 恩給ハ 成ルホド 戦争ハ 所得ハ 所得税ハ 所管事務政府 手形ハ 採択スルコトニ 揭載ス 支出ハ 政治上ノ 整理ハ 於キマ 於キマスル 日本銀行ハ 是ダケノ 最前 有之 朗読致 条本法 条裁判所 案外 検事ハ 樣ナコトハ 求ムル 決算ハ 海軍ハ 海軍大臣ハ 減ズルト 為スコトヲ得 為スヘシ 理事ハ 申シマスルト 番地農 異議アリマセヌ 異議アリマセヌカ 異議ナイト 異議ナイモ 異議ナイモノト 異議ハゴザイマセヌカ 知ラヌガ 石炭ハ 税率ハ 稱スルハ 積リデゴザイマス 答えヘヲ 米国ハ 至当ナリト 致サセマス 航路ハ 行キタイ 見マスルト 規定ハ本法 言ウテ 詰めマリ 詰めリ 話ノヤウニ 謂フニ 議会デ 議会ハ 議案ハ朗読 議決致 議決致候 議院ハ 費用ハ 趣意ハ 農工銀行ハ 農林大臣ハ 述ニナリマシタ 這人 過日 道路ハ 郞君男爵 郞呈 部隊ハ 金庫ハ 鉄道ハ 鑑ミマシテ 関シマシテハ 陸軍ハ 頂キタイ 齡児童""".split())
PERSON17=frozenset("近衛篤麿 井上角五郎 川崎安之助 青山憲三 加藤高明 近衛文麿".split())
TOPIC17=frozenset("産業組合中央金庫 負債整理組合中央金庫 農事実行組合 農業実行組合 粗製糖 銀行券".split())
ID17_TERMS=PERSON17|TOPIC17
GLYPHS17={"衛":"衞","郎":"郞","青":"靑","産":"產","実":"實","券":"劵"}
def spellings17(w):
    return tuple(sorted(set("".join(p) for p in product(*[(c,GLYPHS17[c]) if c in GLYPHS17 else (c,) for c in w]))))
VARIANTS17={w:spellings17(w) for w in ID17_TERMS}
# Only explicit complete aliases for the same historical topic/person.
ALIASES17=frozenset(v for w,vs in VARIANTS17.items() for v in vs if v!=w)
NEW_RANK_ONLY=REVIEWED17|ALIASES17
ID17_RANK_ONLY=base16.ID16_RANK_ONLY|NEW_RANK_ONLY
PRESERVE17=frozenset("粗製 実行組合 延べ 鈴木 桂 原 森 蕃 漁業組合 速記者 放資 下げ戻し 下げ戻し法 乙号 追加 追加予算 備荒貯蓄 トラコーマ シベリア".split())|base16.PRESERVE16
PROTECTED_REVIEW=base16.PROTECTED_REVIEW|ID17_TERMS
SEARCH_WATCH=base16.SEARCH_WATCH|ID17_RANK_ONLY|ID17_TERMS|PRESERVE17
GROUPED17={}
for w,vs in VARIANTS17.items():
    for v in vs:GROUPED17.setdefault(v[0],[]).append((w,v))
ORACLE17={w:re.compile("|".join(re.escape(v) for v in sorted(vs,key=lambda v:(-len(v),v)))) for w,vs in VARIANTS17.items()}

def extra_display_stop(w):
    if w in ID17_TERMS:return False
    if w in ID17_RANK_ONLY:return True
    return base16.extra_display_stop(w)

def count17(body):
    result=Counter()
    for ch,entries in GROUPED17.items():
        if ch not in body:continue
        for w,v in entries:
            n=body.count(v)
            if n:result[w]+=n
    return result

def oracle17(body):
    return Counter({w:n for w,p in ORACLE17.items() if (n:=sum(1 for _ in p.finditer(body)))})

def apply17(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics):
    exact=count17(body)
    affected=(ID17_TERMS & counts.keys())|exact.keys()
    if not affected:return
    for w in affected:
        dropped=counts.pop(w,0)
        if dropped:diagnostics["id17_replaced_candidate_hits"]+=dropped
        lexical.pop(w,None);person_terms.pop(w,None)
        phrase_words.discard(w);name_protected.discard(w)
    for c in (nested,lexical_nested):
        for pair in list(c):
            if pair[0] in affected or pair[1] in affected:del c[pair]
    for w,n in exact.items():
        counts[w]=n;lexical[w]=n;phrase_words.add(w)
        if w in PERSON17:person_terms[w]=n;name_protected.add(w)
        diagnostics["id17_literal:"+w]+=n

def stage_code(base:Path,target:Path,version:str):
    assert version==VERSION
    base16.stage_code(base,target,base16.VERSION)
    p=target/"trends_normalize.py"
    s=replace_once(p.read_text(encoding="utf-8"),"ANALYSIS_REVISION = 'ID-0.16.0'","ANALYSIS_REVISION = 'ID-0.17.0'")
    s+="\n# ID-0.17.0: protect exact full terms\nPROTECTED = PROTECTED | frozenset("+repr(sorted(ID17_TERMS))+")\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_stopwords.py"
    s=p.read_text(encoding="utf-8")
    s+="\nfrom imperial_id17_policy import ID17_RANK_ONLY, extra_display_stop\nDISPLAY_ONLY_STOP = DISPLAY_ONLY_STOP | ID17_RANK_ONLY\nDISPLAY_RANKING_STOP = RANKING_STOP | DISPLAY_ONLY_STOP\ndef display_rankable(word):\n    return rankable(word) and word not in DISPLAY_ONLY_STOP and not extra_display_stop(word)\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_public.py"
    s=replace_once(p.read_text(encoding="utf-8"),"from imperial_id16_policy import extra_display_stop","from imperial_id17_policy import extra_display_stop")
    p.write_text(s,encoding="utf-8")
    p=target/"trends_metrics.py"
    s=replace_once(p.read_text(encoding="utf-8"),"from imperial_id16_policy import apply16","from imperial_id16_policy import apply16\nfrom imperial_id17_policy import apply17")
    anchor="            apply16(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics)"
    s=replace_once(s,anchor,anchor+"\n            apply17(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics)")
    p.write_text(s,encoding="utf-8")
    p=target/"benchmark_trends_metrics.py"
    s=p.read_text(encoding="utf-8").replace("帝国議会独立研究 ID-0.16.0","帝国議会独立研究 ID-0.17.0")
    s=replace_once(s,'    detail={"version":1,','    report["method"]+=" ID-0.17.0は特徴語200位までの監査に基づく完全一致の順位限定除外と原文確認済みの完全姓名・制度名・複合語12種の再計数。その他の原文・検索候補・分母・従前復元語は保持。"\n    detail={"version":1,')
    p.write_text(s,encoding="utf-8")

def self_test():
    base16.self_test()
    assert len(REVIEWED17)==340 and len(ID17_TERMS)==12
    assert not NEW_RANK_ONLY & base16.ID16_RANK_ONLY
    assert not ID17_RANK_ONLY & (PROTECTED_REVIEW|PRESERVE17)
    assert not ID17_TERMS & (base16.ID16_TERMS|RESTORE_TERMS|HISTORY_TERMS|LITERAL_TERMS)
    assert all(extra_display_stop(w) for w in NEW_RANK_ONLY)
    assert all(not extra_display_stop(w) for w in ID17_TERMS|PRESERVE17|PROTECTED_REVIEW)
    body="近衞篤麿。井上角五郞。川崎安之助。靑山憲三。加藤高明。近衞文麿。產業組合中央金庫。負債整理組合中央金庫。農事實行組合。農業實行組合。粗製糖。銀行劵。"
    expected=oracle17(body)
    assert expected==count17(body)==Counter({w:1 for w in ID17_TERMS}),expected
    c=Counter({"粗製":3,"実行組合":4,"銀行":7,"近衛篤麿":9});n=Counter();lex=Counter(c);ln=Counter();phr=set(c);pe=Counter({"近衛篤麿":9});np=set(pe);d=Counter()
    apply17(body,c,n,lex,ln,phr,pe,np,d)
    assert c["粗製"]==3 and c["実行組合"]==4 and c["銀行"]==7
    assert all(c[w]==1 for w in ID17_TERMS) and all(pe[w]==1 for w in PERSON17)
    BLOCKED.clear();OBSERVED.clear()
if __name__=="__main__":self_test()
