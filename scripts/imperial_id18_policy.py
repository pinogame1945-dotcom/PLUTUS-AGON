"""ID-0.18.0: exact display-only audit, full-term restoration and literal span repair."""
from collections import Counter
from pathlib import Path
import re
import imperial_id17_policy as base17
from imperial_id17_policy import *
from imperial_runner import replace_once
VERSION="ID-0.18.0"
BASE17_BLOB="3585ec600b5b84ce0a408ce96d74e6bc82ca9867"
REVIEW_RUN=53157796367
REVIEWED18=frozenset(['アツテ', 'イカラ', 'ガアリマス', 'ガアリマセヌカラ', 'ガナイ', 'キノ', 'クテ居', 'サウト', 'シタノデアル', 'シマスルモノハ', 'シヲ', 'ジマシタ', 'スハ', 'スレバ', 'セバ', 'セラレタシトノ', 'セラレタシトノ旨趣', 'セル', 'トデ', 'ネヲ', 'ハクハ', 'ハレマシタガ', 'ハ予算', 'ハ官制', 'ハ本員', 'ハ特許', 'ハ現行法', 'ハ税制', 'ハ買収', 'ハ農村', 'ハ陪審', 'バヌト', 'ヒマスノデ', 'ヒ切り', 'フノ', 'フノデ', 'フノデアリマ', 'フノデス', 'フヤウニ', 'マツテ', 'メマスル', 'ヤウナコトヲ', 'ラウト', 'ラヌガ', 'ルノデアリ', 'ルマデ', '丈ケノ', '上ケ', '下ル', '予算外国', '二箇', '仕舞いフ', '判所', '受クヘシ', '可決アランコトヲ希望', '同日', '同月', '同郡', '同項', '呉レト', '四箇', '基キテ', '大臣男爵', '太田書記官朗読', '子バナラヌ', '尋子', '小原書記官朗読', '尙御', '尙此', '尤モナ', '屬製', '必要ガアルト', '恐れアル', '所有者ハ', '挙ゲテ', '於キマシ', '明年', '時日', '有賀書記官朗読', '期議会', '末項', '本案提出', '歳々', '殆ンド', '法中改正法律案', '種所得', '箇年以内', '経サルモ', '縱令', '聽人', '規宗', '規宗制', '言ハナケレバナラヌ', '言ハレル', '調ベテ', '賛成イタシマス', '述ベテ'])
ALIASES18={'依賴': '依頼', '鎭守': '鎮守', '鑄造': '鋳造', '歸順': '帰順', '屬官': '属官', '鷄卵': '鶏卵', '囑託': '嘱託', '横濱市': '横浜市', '大禮': '大礼', '獎励': '奨励', '樣式': '様式', '宣傳': '宣伝', '屬地': '属地', '付屬地': '付属地', '歸屬': '帰属', '鹿兒島': '鹿児島', '鹿兒島県': '鹿児島県', '肝屬郡': '肝属郡', '嚴罰': '厳罰', '愼重': '慎重', '愼重考慮': '慎重考慮', '付帶決議': '付帯決議', '旣設': '既設', '稻熱': '稲熱', '渴水': '渇水', '獻金': '献金', '鑄物': '鋳物'}
PERSON18=frozenset(['中野正剛', '井出繁三郎', '奥繁三郎', '小山松寿', '小山邦太郎', '小川邦太郎', '山本権兵衛', '岡田忠彦', '広田弘毅', '徳川家達', '有馬秀雄', '松田正久', '林繁蔵', '浜口雄幸', '牧野賤男', '篠原和市', '米内光政', '若槻礼次郎', '菅野善右衛門', '藤沢幾之輔', '金沢安之助', '長谷場純孝', '青木雷三郎', '高橋直治', '鳩山和夫'])
INSTITUTION18=frozenset(['産業組合中央会'])
FULL18=PERSON18|INSTITUTION18|frozenset(ALIASES18.values())
CONTEXT18={'井上角': ['井上角五郎'], '和夫': ['鳩山和夫'], '篤麿': ['近衛篤麿'], '善右衛門': ['菅野善右衛門'], '正久': ['松田正久'], '家達': ['徳川家達'], '純孝': ['長谷場純孝'], '公爵徳川': ['公爵徳川家達'], '直治': ['高橋直治'], '権兵衛': ['山本権兵衛'], '衆議院議長奥': ['衆議院議長奥繁三郎'], '長奥': ['議長奥繁三郎'], '院議長奥繁三': ['衆議院議長奥繁三郎'], '正剛': ['中野正剛'], '禮次': ['若槻礼次郎'], '若槻禮次': ['若槻礼次郎'], '和市': ['篠原和市'], '秀雄': ['有馬秀雄'], '雄幸': ['浜口雄幸'], '繁蔵': ['林繁蔵'], '幾之輔': ['藤沢幾之輔'], '牧野賤': ['牧野賤男'], '文麿': ['近衛文麿'], '雷三': ['青木雷三郎'], '弘毅': ['広田弘毅'], '小山松': ['小山松寿'], '小山邦太': ['小山邦太郎'], '憲三': ['青山憲三'], '光政': ['米内光政'], '岡田忠': ['岡田忠彦'], '安之助': ['川崎安之助', '金沢安之助'], '繁三': ['奥繁三郎', '井出繁三郎'], '邦太': ['小山邦太郎', '小川邦太郎'], '高明': ['加藤高明'], '産業組合中央': ['産業組合中央金庫', '産業組合中央会'], 'ベル': ['述ベル'], 'トル': ['メートル'], 'マン': ['アリマン', 'マンガン', 'ワン・マン', 'ワン·マン', 'ワンマン'], '味方': []}
# These local glyph equivalents are used only for explicit audited terms, not
# for tokenizer input, baseline denominator or the stored original speech.
GLYPHS18=str.maketrans({'衞':'衛','郞':'郎','壽':'寿','澤':'沢','禮':'礼','濱':'浜','廣':'広','奧':'奥','產':'産','實':'実','國':'国','豫':'予','藏':'蔵','屬':'属','權':'権','蠶':'蚕','腦':'脳','會':'会','德':'徳','敎':'教','舊':'旧','邊':'辺','眞':'真','靑':'青','關':'関','圓':'円','內':'内','逹':'達','賴':'頼','嚴':'厳','囑':'嘱','傳':'伝','愼':'慎','旣':'既','橫':'横','歸':'帰','渴':'渇','獎':'奨','奬':'奨','勵':'励','獻':'献','稻':'稲','鎭':'鎮','鑄':'鋳','鷄':'鶏','兒':'児','縣':'県','樣':'様','帶':'帯','彥':'彦','賤':'賤'})
def canonical18(body):
    return body.translate(GLYPHS18).replace("附属地","付属地").replace("附帯決議","付帯決議")
# Exact old aliases remain as searchable candidate rows; canonical form receives
# verified full occurrence counts, and only duplicate labels leave rankings.
ALIAS_LABELS18=frozenset(ALIASES18)|frozenset(("附属地","附帶決議","附帯決議","奬勵","奬励","獎勵","橫濱市","鹿兒島縣"))
NEW_RANK_ONLY=REVIEWED18|ALIAS_LABELS18|frozenset(("味方ハ",))
ID18_RANK_ONLY=base17.ID17_RANK_ONLY|NEW_RANK_ONLY
ID18_TERMS=FULL18|frozenset(CONTEXT18)
PRESERVE18=base17.PRESERVE17|frozenset(("チタ","ゼノア","ボルネオ","ロシア","ロシア政府","命令航路","方里","植場","味方","メートル","マンガン","安之助","繁三","粗製","実行組合","延べ","組合中央金庫","非難","西比利亜"))
PROTECTED_REVIEW=base17.PROTECTED_REVIEW|FULL18
SEARCH_WATCH=base17.SEARCH_WATCH|ID18_RANK_ONLY|ID18_TERMS|PRESERVE18
# Terms still uncertain after representative review are not guessed or broadly removed.
HOLD18=frozenset(['T未満', 'おた', 'はす', 'イガ', 'カリ', 'グル', 'シン', 'ニーナ', 'ルイ', '亙', '伸', '傳染め', '充', '創', '努', '劵法', '務', '勝', '勧', '区選出', '十四条', '取上', '呎六吋', '味方', '味方ハ', '壽', '孟', '実', '審', '左衛門', '延べ', '引き上ゲ', '待ち', '後藤内務', '徹', '心持ち', '忠', '據調', '樂', '泰', '洪', '渉', '潭', '燃', '産業組合連合', '登', '眞', '穰', '練', '義', '臨時国庫', '藉', '西比利亜', '要', '豐', '貞', '返し', '透', '遂', '雲丹', '高橋大蔵'])
def extra_display_stop(w):
    if w in FULL18:return False
    if w in ID18_RANK_ONLY:return True
    return base17.extra_display_stop(w)
# Context only: subtract occurrences whose spans lie in explicit full names or
# compound forms. Independent regex oracle below independently masks the spans.
MASK18={w:re.compile("|".join(re.escape(v) for v in sorted(set(vs),key=lambda t:(-len(t),t)))) for w,vs in CONTEXT18.items() if vs}
FORMS18={w:canonical18(w) for w in ID18_TERMS}
LITERAL18={w:re.compile(re.escape(v)) for w,v in FORMS18.items()}
GROUP18={}
for w in ID18_TERMS:GROUP18.setdefault(FORMS18[w][0],[]).append(w)
def count18(body):
    b=canonical18(body)
    out=Counter();blocked=Counter()
    for ch,ws in GROUP18.items():
        if ch not in b:continue
        for w in ws:
            n=b.count(FORMS18[w])
            if not n:continue
            if w in MASK18:
                removed=sum(m.group().count(FORMS18[w]) for m in MASK18[w].finditer(b))
                assert removed<=n
                if removed:blocked[w]=removed
                n-=removed
            if n:out[w]=n
    return out,blocked
def oracle18(body):
    b=canonical18(body)
    out=Counter();blocked=Counter()
    for ch,ws in GROUP18.items():
        if ch not in b:continue
        for w in ws:
            hits=list(LITERAL18[w].finditer(b))
            if not hits:continue
            marked=list(MASK18[w].finditer(b)) if w in MASK18 else []
            n=sum(any(z.start()<=h.start() and h.end()<=z.end() for z in marked) for h in hits)
            if n:blocked[w]=n
            if len(hits)>n:out[w]=len(hits)-n
    return out,blocked
def apply18(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics):
    exact,blocked=count18(body)
    affected=(ID18_TERMS & counts.keys())|exact.keys()
    for w,n in blocked.items():diagnostics["id18_context_removed:"+w]+=n
    if not affected:return
    for w in affected:
        old=counts.pop(w,0)
        if old:diagnostics["id18_replaced_candidate_hits"]+=old
        lexical.pop(w,None);person_terms.pop(w,None);phrase_words.discard(w);name_protected.discard(w)
    for c in (nested,lexical_nested):
        for pair in list(c):
            if pair[0] in affected or pair[1] in affected:del c[pair]
    for w,n in exact.items():
        counts[w]=n;lexical[w]=n;phrase_words.add(w)
        if w in PERSON18:person_terms[w]=n;name_protected.add(w)
        diagnostics["id18_literal:"+w]+=n
def stage_code(base:Path,target:Path,version:str):
    assert version==VERSION
    base17.stage_code(base,target,base17.VERSION)
    p=target/"trends_normalize.py"
    s=replace_once(p.read_text(encoding="utf-8"),"ANALYSIS_REVISION = 'ID-0.17.0'","ANALYSIS_REVISION = 'ID-0.18.0'")
    s+="\n# ID-0.18.0: protected complete terms\nPROTECTED = PROTECTED | frozenset("+repr(sorted(FULL18))+")\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_stopwords.py"
    s=p.read_text(encoding="utf-8")
    s+="\nfrom imperial_id18_policy import ID18_RANK_ONLY, extra_display_stop\nDISPLAY_ONLY_STOP = DISPLAY_ONLY_STOP | ID18_RANK_ONLY\nDISPLAY_RANKING_STOP = RANKING_STOP | DISPLAY_ONLY_STOP\ndef display_rankable(word):\n    return rankable(word) and word not in DISPLAY_ONLY_STOP and not extra_display_stop(word)\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_public.py"
    s=replace_once(p.read_text(encoding="utf-8"),"from imperial_id17_policy import extra_display_stop","from imperial_id18_policy import extra_display_stop")
    p.write_text(s,encoding="utf-8")
    p=target/"trends_metrics.py"
    s=replace_once(p.read_text(encoding="utf-8"),"from imperial_id17_policy import apply17","from imperial_id17_policy import apply17\nfrom imperial_id18_policy import apply18")
    anchor="            apply17(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics)"
    s=replace_once(s,anchor,anchor+"\n            apply18(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics)")
    p.write_text(s,encoding="utf-8")
    p=target/"benchmark_trends_metrics.py"
    s=p.read_text(encoding="utf-8").replace("帝国議会独立研究 ID-0.17.0","帝国議会独立研究 ID-0.18.0")
    s=replace_once(s,'    detail={"version":1,','    report["method"]+=" ID-0.18.0は200位全枠監査に基づく順位限定除外・原文完全語の再計数と、指定完全語の内部にある断片だけを除く文脈修正。原文・分母・既存復元語を保持し未確認表記は保留する。"\n    detail={"version":1,')
    p.write_text(s,encoding="utf-8")
def self_test():
    base17.self_test()
    assert len(REVIEWED18)==97 and len(ALIASES18)==27
    assert not REVIEWED18 & base17.ID17_RANK_ONLY
    assert not ID18_RANK_ONLY & (PROTECTED_REVIEW|PRESERVE18)
    assert not ID18_TERMS & (base17.ID17_TERMS|ID16_TERMS|RESTORE_TERMS|HISTORY_TERMS|LITERAL_TERMS)
    assert all(extra_display_stop(w) for w in NEW_RANK_ONLY)
    assert all(not extra_display_stop(w) for w in FULL18|PRESERVE18|PROTECTED_REVIEW)
    body="井上角五郞。井上角。德川家逹。公爵德川家逹。米內光政。近衞篤麿。近衞文麿。奧繁三郞。井出繁三郞。川崎安之助。金澤安之助。安之助。述ベル。ベル。メートル。トル。アリマン。マンガン。ワン・マン。マン。御方ハ。味方。味方ハ。宣傳。宣伝。附帶決議。付帯決議。產業組合中央金庫。產業組合中央會。"
    exact,blocked=count18(body)
    assert (exact,blocked)==oracle18(body),(exact,blocked,oracle18(body))
    for w,n in {"井上角":1,"徳川家達":2,"米内光政":1,"奥繁三郎":1,"井出繁三郎":1,"金沢安之助":1,"安之助":1,"ベル":1,"トル":1,"マン":1,"味方":2,"宣伝":2,"付帯決議":2,"産業組合中央会":1}.items():assert exact[w]==n,(w,exact)
    assert all(exact[w]==0 for w in ("家達","公爵徳川","光政","篤麿","文麿","繁三","産業組合中央")),exact
    assert blocked["安之助"]==2 and blocked["マン"]==3 and blocked["産業組合中央"]==2
    c=Counter({"味方":99,"井上角":99,"ベル":23,"御方":3,"井上角五郎":1,"宣傳":1,"銀行":7})
    n=Counter();lex=Counter(c);ln=Counter();phr=set(c);pe=Counter();np=set();d=Counter()
    apply18(body,c,n,lex,ln,phr,pe,np,d)
    assert c["味方"]==2 and c["ベル"]==1 and c["御方"]==3 and c["井上角五郎"]==1 and c["宣傳"]==1 and c["銀行"]==7
    assert all(c[w]==v for w,v in exact.items())
    BLOCKED.clear();OBSERVED.clear()
if __name__=="__main__":self_test()
