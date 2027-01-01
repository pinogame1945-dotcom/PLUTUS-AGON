"""ID-0.19.0: audited rank exclusions, complete terms and verified boundary token corrections."""
from collections import Counter
from pathlib import Path
import re
import imperial_id18_policy as base18
from imperial_id18_policy import *
from imperial_runner import replace_once
VERSION="ID-0.19.0"
BASE18_BLOB="0260da61243d2792b5a9426de0e71dfd60684bc4"
REVIEW_RUN=53163327484
REVIEWED19=frozenset(['T未満', 'はす', 'べた', 'イガ', 'イタシテ居', 'ガアリマスカラ', 'ガアルカラ', 'グル', 'ケヲ', 'シン', 'スルノハ', 'スルモノハ', 'デアルガ', 'トル', 'ノトキニ', 'ハナイ', 'ハ同意', 'ハ失業', 'ハ当事者', 'ベマス', 'ベル', 'マン', 'ルイ', '十四条', '十条', '台湾ハ', '味方ハ起立', '子バナラヌト', '左樣デス', '求メマス', '申上ケ', '衆議院議', '負債整', '遂', '院議長奥'])
ALIASES19={"聽取":"聴取","引き上ゲ":"引き上げ"}
# Preserve the existing immutable シベリア oracle; 西比利亜 remains pending.
HOLD19=frozenset(("西比利亜","傳染め","延べ","據調","劵法"))
NEW_RANK_ONLY=REVIEWED19|frozenset(ALIASES19)
ID19_RANK_ONLY=base18.ID18_RANK_ONLY|NEW_RANK_ONLY
# Explicit source-attested forms only; do not normalize these globally.
FULL19_VARIANTS={
    "シアトル":("シアトル","シヤトル"),
    "ツベルクリン":("ツベルクリン",),
    "サラリーマン":("サラリーマン",),
    "カメラマン":("カメラマン",),
    "アングロノルマン":("アングロノルマン","アングロ・ノルマン","アングロ·ノルマン"),
    "衆議院議員":("衆議院議員",), "衆議院議長":("衆議院議長",),
    "負債整理":("負債整理",),
    "鎮守府":("鎮守府",), "鎮守神":("鎮守神",),
    "乗組員":("乗組員",), "属地主義":("属地主義",),
    "国有財産法":("国有財産法",),
    "酒精含有飲料":("酒精含有飲料",),
    "震災手形善後処理法":("震災手形善後処理法","震災手形ノ善後処理法"),
    "稲熱病":("稲熱病",),
    "産業組合連合会":("産業組合連合会","産業組合連合曾"),
    "臨時国庫証券":("臨時国庫証券",),
    "後藤内務大臣":("後藤内務大臣",),
    "高橋大蔵大臣":("高橋大蔵大臣",),
    "日月潭":("日月潭",),
    "聴取":("聴取",),
    "引き上げ":("引き上げ","引き上ゲ","引上げ","引上ゲ"),
    "松平頼寿":("松平頼寿",), "斎藤実":("斎藤実",),
    "長谷川泰":("長谷川泰",), "高野孟矩":("高野孟矩",),
    "増田穰三":("増田穰三",), "真鍋勝":("真鍋勝",),
    "豊橋":("豊橋",), "倉元要一":("倉元要一",),
    "田中義一":("田中義一",),
    "洪牙利":("洪牙利",),
}
PERSON19=frozenset(("松平頼寿","斎藤実","長谷川泰","高野孟矩","増田穰三","真鍋勝","倉元要一","田中義一"))
FULL19=frozenset(FULL19_VARIANTS)
# Earlier exact source counters are frozen. 鎮守, 属地, 稲熱 receive complete-term
# supplements but their previous count is not replaced; ambiguous one-character
# labels are left unchanged. These 8 only suppress occurrences in known spans.
CONTEXT19={
    "組員":("乗組員",),
    "財産法":("国有財産法",),
    "酒精含有":("酒精含有飲料",),
    "善後処理法":("震災手形善後処理法","震災手形ノ善後処理法"),
    "産業組合連合":("産業組合連合会","産業組合連合曾"),
    "臨時国庫":("臨時国庫証券",),
    "後藤内務":("後藤内務大臣",),
    "高橋大蔵":("高橋大蔵大臣",),
    "潭":("日月潭",),
}
ID19_TERMS=FULL19|frozenset(CONTEXT19)
PRESERVE19=base18.PRESERVE18|frozenset(("雲丹","ニーナ","おた","災い","グループ","シンヂケート","鎮守","属地","稲熱","延べ","カリ","回復","ソーダ"))
# Existing global ranking policy still governs generic titles; full source
# counts are protected against nested pruning without unblocking old stops.
PROTECTED_REVIEW=base18.PROTECTED_REVIEW|(FULL19-base18.ID18_RANK_ONLY)
SEARCH_WATCH=base18.SEARCH_WATCH|ID19_RANK_ONLY|ID19_TERMS|PRESERVE19|HOLD19
GLYPHS19=str.maketrans({"聯":"連","證":"証","劵":"券","聽":"聴","豐":"豊","齋":"斎","齊":"斉","乘":"乗","飮":"飲","財":"財","增":"増","穣":"穰","價":"価"})
def canonical19(body):
    return base18.canonical18(body).translate(GLYPHS19)
def extra_display_stop(w):
    if w in NEW_RANK_ONLY:return True
    return base18.extra_display_stop(w)
# Join only a single physical newline inside the specified word, including CRLF,
# not arbitrary spaces or across paragraph breaks. Keep source and tokenizer input.
GAP=r"(?:[ \t]*\r?\n[ \t]*)?"
def pattern(v):
    return GAP.join(map(re.escape,v))
def variants_regex(vs):
    return re.compile("|".join(pattern(v) for v in sorted(set(vs),key=lambda s:(-len(s),s))))
FULL_RE={w:variants_regex(vs) for w,vs in FULL19_VARIANTS.items()}
CTX_RE={w:(variants_regex((w,)),variants_regex(vs)) for w,vs in CONTEXT19.items()}
FIRST={w:{v[0] for v in vs} for w,vs in FULL19_VARIANTS.items()}
def count19(body):
    b=canonical19(body)
    out=Counter();blocked=Counter()
    for w,rx in FULL_RE.items():
        if any(ch in b for ch in FIRST[w]):
            n=sum(1 for _ in rx.finditer(b))
            if n:out[w]=n
    for w,(rx,mask) in CTX_RE.items():
        if w[0] not in b:continue
        hits=list(rx.finditer(b)); n=len(hits)
        if not n:continue
        removed=sum(len(rx.findall(m.group())) for m in mask.finditer(b))
        assert removed<=n
        if removed:blocked[w]=removed
        if n>removed:out[w]=n-removed
    return out,blocked
# Independent span oracle: search each explicitly attested spelling, deduplicate
# equal/overlapping spans, then test containment against the compiled parents.
def oracle19(body):
    b=canonical19(body);out=Counter();blocked=Counter()
    def spans(vs):
        seen=set()
        for v in vs:
            if v[0] not in b:continue
            for m in re.finditer(pattern(v),b):seen.add(m.span())
        hits=[];end=-1
        for start,stop in sorted(seen,key=lambda x:(x[0],-x[1])):
            if start>=end:hits.append((start,stop));end=stop
        return hits
    for w,vs in FULL19_VARIANTS.items():
        hits=spans(vs)
        if hits:out[w]=len(hits)
    for w,parents in CONTEXT19.items():
        hits=spans((w,))
        if not hits:continue
        marks=spans(parents)
        n=sum(any(a<=s and e<=z for a,z in marks) for s,e in hits)
        if n:blocked[w]=n
        if len(hits)>n:out[w]=len(hits)-n
    return out,blocked
def apply19(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics):
    exact,blocked=count19(body)
    affected=(ID19_TERMS & counts.keys())|exact.keys()
    for w,n in blocked.items():diagnostics["id19_context_removed:"+w]+=n
    for w in affected:
        old=counts.pop(w,0)
        if old:diagnostics["id19_replaced_candidate_hits"]+=old
        lexical.pop(w,None);person_terms.pop(w,None);phrase_words.discard(w);name_protected.discard(w)
    if affected:
        for c in (nested,lexical_nested):
            for pair in list(c):
                if pair[0] in affected or pair[1] in affected:del c[pair]
    for w,n in exact.items():
        counts[w]=n;lexical[w]=n;phrase_words.add(w)
        if w in PERSON19:person_terms[w]=n;name_protected.add(w)
        diagnostics["id19_literal:"+w]+=n
# Exact offsets for the unchanged chunks() segmentation (same split and strip).
def chunks19(body,max_chars=3500):
    from trends_core import SPLIT
    previous=0
    def emit(a,z):
        segment=body[a:z]
        start=a+len(segment)-len(segment.lstrip())
        segment=segment.strip()
        for off in range(0,len(segment),max_chars):
            yield segment[off:off+max_chars],start+off
    for m in SPLIT.finditer(body):
        yield from emit(previous,m.start());previous=m.end()
    yield from emit(previous,len(body))
BOUNDARY19=frozenset(("雲丹","ニーナ","おた","災い"))
# Require actual morpheme's normalization AND surface AND a source-attested
# boundary. Baseline counting happens before this gate. Real literal labels
# and other uses remain untouched; no global newline or OCR substitution.
def boundary19(modern,part_start,item):
    label=item.normalized_form();surface=item.surface()
    if label not in BOUNDARY19:return None
    s=part_start+item.begin();e=part_start+item.end()
    if modern[s:e]!=surface:return None
    before=modern[max(0,s-16):s];after=modern[e:e+16]
    if label=="雲丹" and surface in ("ウニ","うに") and re.search(r"[ヤヨやよ][ \t]*\r?\n[ \t]*$",before):return label
    if label=="ニーナ" and surface in ("ニナ","にな") and re.match(r"[ \t]*\r?\n[ \t]*[ルリラレッツるりられっつ]",after):return label
    if label=="おた" and surface=="ヲタ" and before.endswith(tuple("変變売賣分貰残殘")):return label
    if label=="災い" and surface=="災" and re.search(r"震[ \t]*\r?\n[ \t]*$",before):return label
    return None
def stage_code(base:Path,target:Path,version:str):
    assert version==VERSION
    base18.stage_code(base,target,base18.VERSION)
    p=target/"trends_normalize.py"
    s=replace_once(p.read_text(encoding="utf-8"),"ANALYSIS_REVISION = 'ID-0.18.0'","ANALYSIS_REVISION = 'ID-0.19.0'")
    s+="\n# ID-0.19.0: protected exact complete terms\nPROTECTED = PROTECTED | frozenset("+repr(sorted(FULL19))+")\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_stopwords.py"
    s=p.read_text(encoding="utf-8")
    s+="\nfrom imperial_id19_policy import ID19_RANK_ONLY, extra_display_stop\nDISPLAY_ONLY_STOP = DISPLAY_ONLY_STOP | ID19_RANK_ONLY\nDISPLAY_RANKING_STOP = RANKING_STOP | DISPLAY_ONLY_STOP\ndef display_rankable(word):\n    return rankable(word) and word not in DISPLAY_ONLY_STOP and not extra_display_stop(word)\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_public.py"
    s=replace_once(p.read_text(encoding="utf-8"),"from imperial_id18_policy import extra_display_stop","from imperial_id19_policy import extra_display_stop")
    p.write_text(s,encoding="utf-8")
    p=target/"trends_metrics.py"
    s=replace_once(p.read_text(encoding="utf-8"),"from imperial_id18_policy import apply18","from imperial_id18_policy import apply18\nfrom imperial_id19_policy import apply19, chunks19, boundary19")
    s=replace_once(s,"        for part in chunks(modern):","        for part,part_start in chunks19(modern):")
    anchor="                if observe_for_run(item.surface(), normalized, pos, part[item.end():item.end()+4], part[max(0,item.begin()-4):item.begin()]):"
    s=replace_once(s,anchor,"                bad=boundary19(modern,part_start,item)\n                if bad:\n                    diagnostics['id19_boundary_removed:'+bad]+=1\n                    flush();continue\n"+anchor)
    anchor="            apply18(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics)"
    s=replace_once(s,anchor,anchor+"\n            apply19(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics)")
    p.write_text(s,encoding="utf-8")
    p=target/"benchmark_trends_metrics.py"
    s=p.read_text(encoding="utf-8").replace("帝国議会独立研究 ID-0.18.0","帝国議会独立研究 ID-0.19.0")
    s=replace_once(s,'    detail={"version":1,','    report["method"]+=" ID-0.19.0は厳密な順位限定除外、原文完全語・明示複合語の再計数、正規化語形と原文境界が一致した誤抽出だけを遮断する。発言原文・分母は維持。"+chr(10)\n    detail={"version":1,')
    p.write_text(s,encoding="utf-8")
def self_test():
    base18.self_test()
    assert len(REVIEWED19)==35 and not REVIEWED19&base18.ID18_RANK_ONLY
    assert not ID19_TERMS&(base18.ID18_TERMS|ID17_TERMS|ID16_TERMS|RESTORE_TERMS|HISTORY_TERMS|LITERAL_TERMS)
    assert not NEW_RANK_ONLY&(base18.PROTECTED_REVIEW|base18.PRESERVE18|FULL19)
    assert all(extra_display_stop(w) for w in NEW_RANK_ONLY)
    assert all(not extra_display_stop(w) for w in PRESERVE19)
    raw="鎭守\n府。鎭守神。乘\r\n組員。組員。國有財産法。財産法。酒精含有\n飮料。酒精含有。產業組合聯合會。產業組合聯合曾。臨時國庫證劵。後藤內務大\n臣。高橋大藏大臣。日月\n潭。潭。シヤトル。シアトル。聽取。聴取。引上ゲ。引き上げ。齋藤實。松平賴壽。"
    result,blocked=count19(raw)
    assert (result,blocked)==oracle19(raw),(result,blocked,oracle19(raw))
    for w,n in {"鎮守府":1,"乗組員":1,"組員":1,"財産法":1,"酒精含有":1,"産業組合連合会":2,"臨時国庫証券":1,"後藤内務大臣":1,"高橋大蔵大臣":1,"日月潭":1,"潭":1,"シアトル":2,"聴取":2,"引き上げ":2,"斎藤実":1,"松平頼寿":1}.items():assert result[w]==n,(w,result)
    assert blocked["組員"]==1 and blocked["産業組合連合"]==2 and blocked["潭"]==1
    assert count19("鎮守\n\n府")[0]["鎮守府"]==0
    class Mock:
        def __init__(self,n,s,a,e):self.n=n;self.s=s;self.a=a;self.e=e
        def normalized_form(self):return self.n
        def surface(self):return self.s
        def begin(self):return self.a
        def end(self):return self.e
    for raw,pos,label,surface in [("ヤ\nウニ聞イテ",2,"雲丹","ウニ"),("ニナ\nラヌ",0,"ニーナ","ニナ"),("變ヲタ",1,"おた","ヲタ"),("震\n災手形",2,"災い","災")]:
        assert boundary19(raw,pos,Mock(label,surface,0,len(surface)))==label
    for label in BOUNDARY19:
        assert not boundary19(label,0,Mock(label,label,0,len(label)))
    BLOCKED.clear();OBSERVED.clear()
if __name__=="__main__":self_test()
