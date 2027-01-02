"""ID-0.20.0: exact and audited-year display exclusions, full lexical repairs and narrow residual boundary guards."""
from collections import Counter
from pathlib import Path
import os,re
import imperial_id19_policy as base19
from imperial_id19_policy import *
from imperial_runner import replace_once
VERSION="ID-0.20.0"
BASE19_BLOB="ab5ae171544f856d72f64e6d01e7a2a876c390b5"
REVIEW_RUN=53169333266
AUDIT_SHA256='772b4502bbc5a25ee076764169ac8f91fc5eb57cfb394984f7e0b23fb49bb5b1'
REVIEWED20=frozenset(['ガアレバ', 'ジマスカラ', 'スルモ', 'ハヌ', 'ハ訴願', '傳染め', '区選出', '右ハ本院', '就イテノ', '立テテ'])
SCOPED20={y:frozenset(ws) for y,ws in {1890: ['延べ', '待ち', '登', '聴取'], 1891: ['登'], 1892: ['鎮守'], 1893: ['延べ', '登', '鎮守'], 1894: ['延べ', '泰'], 1895: ['鎮守'], 1897: ['務', '鎮守'], 1898: ['左衛門'], 1901: ['延べ'], 1902: ['練り', '藤君'], 1903: ['充', '孟', '延べ', '渉'], 1906: ['練'], 1909: ['カリ'], 1910: ['カリ'], 1915: ['穰', '藉', '返し'], 1916: ['貞'], 1917: ['亙'], 1919: ['樂'], 1920: ['西比利亜'], 1922: ['おた', '據調', '洪'], 1923: ['おた', '審', '属地'], 1924: ['勧'], 1927: ['創'], 1928: ['義'], 1929: ['ニーナ', '呎六吋'], 1930: ['充'], 1931: ['劵法'], 1932: ['実'], 1933: ['実', '要'], 1934: ['実'], 1935: ['豐', '返し'], 1936: ['豐'], 1937: ['勝', '透'], 1938: ['壽', '心持ち', '稲熱'], 1939: ['伸', '壽'], 1940: ['透'], 1941: ['壽'], 1942: ['亙'], 1943: ['忠'], 1944: ['努', '徹', '燃'], 1945: ['燃', '眞'], 1946: ['眞']}.items()}
NEW_RANK_ONLY=REVIEWED20
ID20_RANK_ONLY=base19.ID19_RANK_ONLY|NEW_RANK_ONLY
# C (12 slots) is a scoped fallback for residual incomplete labels. B (57)
# is also scoped. Never propagate this year-specific decision corpus-wide.
def scoped_rank_only(year=None):
    if year is None:
        year=os.environ.get("IMPERIAL_RESEARCH_YEAR")
    return SCOPED20.get(int(year),frozenset()) if year else frozenset()
def global_extra_display_stop(w):
    return w in NEW_RANK_ONLY or base19.extra_display_stop(w)
def extra_display_stop(w,year=None):
    return w in scoped_rank_only(year) or global_extra_display_stop(w)
# Preserve ID18 付属地, 鎮守府/稲熱病 and prior complete names. Only
# シベリア replaces an earlier canonical source series, by an explicit audited
# expansion that keeps the old exact source oracle/diagnostic separately.
SUPERSEDED15=frozenset(("シベリア",))
FULL20_VARIANTS={
    "延べ取引":("延取引","延べ取引","延ベ取引"),
    "製錬":("製煉","製錬","製練所"),
    "製錬所":("製煉所","製錬所","製練所"),
    "塩素酸カリ":("塩素酸加里","塩素酸カリ"),
    "塩化カリ":("塩化加里","塩化カリ"),
    "カリー":("カリー",),
    "証拠調":("証拠調",),
    "抵当証券法":("抵当証券法",),
    "証券法":("証券法",),
    "シベリア":("シベリア","西比利亜","西伯利亜"),
}
FULL20=frozenset(FULL20_VARIANTS)
ID20_TERMS=FULL20
# Old 西伯利 (raw contiguous, ID15) remains recognized. A wrapped
# full 西伯利亜 / 西比利亜 is separately attested, never double-counted.
GLYPHS20=str.maketrans({"亞":"亜","鹽":"塩","當":"当","擔":"担","據":"拠"})
def canonical20(body):return base19.canonical19(body).translate(GLYPHS20)
def term_patterns(w,vs):
    ps=[base19.pattern(v) for v in sorted(set(vs),key=lambda v:(-len(v),v))]
    if w=="シベリア":ps.append(re.escape("西伯利"))
    # The documented カリー is a tariff-list headword. Do not count it
    # as a mere prefix of unrelated katakana names (e.g. カリーニン).
    if w=="カリー":ps=[q+r"(?=$|[ \t\r\n。、「」（）()・])" for q in ps]
    return ps
RE20={w:re.compile("|".join(term_patterns(w,vs))) for w,vs in FULL20_VARIANTS.items()}
FIRST20={w:{v[0] for v in vs}|({"西"} if w=="シベリア" else set()) for w,vs in FULL20_VARIANTS.items()}
# Different complete lexical labels may overlap (製錬/製錬所). For the
# law names, explicitly do not credit 抵当証券法 again as standalone 証券法.
def count20(body):
    b=canonical20(body);out=Counter();removed=Counter()
    for w,rx in RE20.items():
        if not any(ch in b for ch in FIRST20[w]):continue
        n=sum(1 for _ in rx.finditer(b))
        if n:out[w]=n
    n=out["抵当証券法"]
    if n:
        assert n<=out["証券法"]
        removed["証券法"]=n
        out["証券法"]-=n
        if not out["証券法"]:del out["証券法"]
    return out,removed
def oracle20(body):
    b=canonical20(body);out=Counter();removed=Counter();hits={}
    for w,vs in FULL20_VARIANTS.items():
        if not any(ch in b for ch in FIRST20[w]):continue
        starts=set()
        for pattern in term_patterns(w,vs):
            starts.update(m.span() for m in re.finditer(pattern,b))
        selected=[];end=-1
        for a,z in sorted(starts,key=lambda s:(s[0],-s[1])):
            if a>=end:selected.append((a,z));end=z
        if selected:hits[w]=selected
    for w,spans in hits.items():
        n=0
        if w=="証券法":
            n=sum(any(a<=s and e<=z for a,z in hits.get("抵当証券法",[])) for s,e in spans)
            if n:removed[w]=n
        if len(spans)>n:out[w]=len(spans)-n
    return out,removed
PROTECTED_REVIEW=base19.PROTECTED_REVIEW|FULL20
PRESERVE20=base19.PRESERVE19|frozenset(("取上","伝染病","伝染病予防法","付属地","鎮守府","稲熱病","カリ","ニーナ","おた"))
SEARCH_WATCH=base19.SEARCH_WATCH|ID20_RANK_ONLY|FULL20|frozenset().union(*SCOPED20.values())|PRESERVE20
def apply20(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics):
    exact,removed=count20(body)
    affected=(ID20_TERMS & counts.keys())|exact.keys()
    for w,n in removed.items():diagnostics["id20_context_removed:"+w]+=n
    for w in affected:
        old=counts.pop(w,0)
        if old:diagnostics["id20_replaced_candidate_hits"]+=old
        lexical.pop(w,None);person_terms.pop(w,None);phrase_words.discard(w);name_protected.discard(w)
    if affected:
        for c in (nested,lexical_nested):
            for pair in list(c):
                if pair[0] in affected or pair[1] in affected:del c[pair]
    for w,n in exact.items():
        counts[w]=n;lexical[w]=n;phrase_words.add(w)
        diagnostics["id20_literal:"+w]+=n
# Eight source-attested OCR preceding characters, with modern glyph equivalent.
# Niina residual source snippets specifically show 色ニナ\n事情, 色ニナ\nコト,
# 色ニナ〓. Block only matching dictionary label + exact surface + context.
# No assumption that these account for all 280 analytic hits.
OTA20_PRE="圖図終行掛使違依買"
NIINA20_AFTER=r"(?:[ \t]*\r?\n[ \t]*(?:事情|コト)|〓)"
BOUNDARY20=frozenset(("ニーナ","おた"))
def new_boundary20(modern,part_start,item):
    label=item.normalized_form();surface=item.surface()
    if label not in BOUNDARY20:return None
    s=part_start+item.begin();e=part_start+item.end()
    if modern[s:e]!=surface:return None
    before=modern[max(0,s-16):s];after=modern[e:e+16]
    if label=="おた" and surface=="ヲタ" and before.endswith(tuple(OTA20_PRE)):return label
    if label=="ニーナ" and surface=="ニナ" and before.endswith("色") and re.match(NIINA20_AFTER,after):return label
    return None
def boundary_capacity20(body):
    return Counter({"おた":len(re.findall("["+OTA20_PRE+"]ヲタ",body)),
                    "ニーナ":len(re.findall("色ニナ"+NIINA20_AFTER,body))})
def stage_code(base:Path,target:Path,version:str):
    assert version==VERSION
    base19.stage_code(base,target,base19.VERSION)
    p=target/"trends_normalize.py"
    s=replace_once(p.read_text(encoding="utf-8"),"ANALYSIS_REVISION = 'ID-0.19.0'","ANALYSIS_REVISION = 'ID-0.20.0'")
    s+="\n# ID20: verified full form protection\nPROTECTED = PROTECTED | frozenset("+repr(sorted(FULL20))+")\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_stopwords.py"
    s=p.read_text(encoding="utf-8")
    s+="\nfrom imperial_id20_policy import ID20_RANK_ONLY, extra_display_stop\nDISPLAY_ONLY_STOP = DISPLAY_ONLY_STOP | ID20_RANK_ONLY\nDISPLAY_RANKING_STOP = RANKING_STOP | DISPLAY_ONLY_STOP\ndef display_rankable(word):\n    return rankable(word) and word not in DISPLAY_ONLY_STOP and not extra_display_stop(word)\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_public.py"
    s=replace_once(p.read_text(encoding="utf-8"),"from imperial_id19_policy import extra_display_stop","from imperial_id20_policy import extra_display_stop, scoped_rank_only")
    s=replace_once(s,'sorted(DISPLAY_RANKING_STOP | {w for w in words if extra_display_stop(w)})','sorted(DISPLAY_RANKING_STOP | scoped_rank_only() | {w for w in words if extra_display_stop(w)})')
    p.write_text(s,encoding="utf-8")
    p=target/"trends_metrics.py"
    s=replace_once(p.read_text(encoding="utf-8"),"from imperial_id19_policy import apply19, chunks19, boundary19","from imperial_id19_policy import apply19, chunks19, boundary19\nfrom imperial_id20_policy import apply20, new_boundary20")
    anchor="                bad=boundary19(modern,part_start,item)"
    s=replace_once(s,anchor,"                bad20=new_boundary20(modern,part_start,item)\n                if bad20:\n                    diagnostics['id20_boundary_removed:'+bad20]+=1\n                    flush();continue\n"+anchor)
    anchor="            apply19(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics)"
    s=replace_once(s,anchor,anchor+"\n            apply20(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics)")
    p.write_text(s,encoding="utf-8")
    p=target/"benchmark_trends_metrics.py"
    s=p.read_text(encoding="utf-8").replace("帝国議会独立研究 ID-0.19.0","帝国議会独立研究 ID-0.20.0")
    s=replace_once(s,'    detail={"version":1,','    report["method"]+=" ID-0.20.0は140枠の監査に基づく年度限定順位抑制と明示された原文完全語の再計数。原文・検索・分母を保持し、西比利亜等の追加表記のみシベリアの原文オラクルを改訂する。"+chr(10)\n    detail={"version":1,')
    p.write_text(s,encoding="utf-8")
def self_test():
    base19.self_test()
    assert len(REVIEWED20)==10 and sum(map(len,SCOPED20.values()))==69
    assert not REVIEWED20 & base19.ID19_RANK_ONLY
    assert not FULL20 & base19.ID19_RANK_ONLY
    assert (ID20_TERMS & (base19.ID19_TERMS|ID18_TERMS|ID17_TERMS|ID16_TERMS|RESTORE_TERMS|HISTORY_TERMS|LITERAL_TERMS))==SUPERSEDED15
    assert all(not global_extra_display_stop(w) for w in FULL20)
    assert extra_display_stop("鎮守",1892) and not extra_display_stop("鎮守",1894)
    assert extra_display_stop("カリ",1909) and not extra_display_stop("カリ",1911)
    assert extra_display_stop("傳染め",1900) and not extra_display_stop("伝染病",1900)
    assert not extra_display_stop("鎮守府",1892) and not extra_display_stop("稲熱病",1938)
    raw="延取引、延べ取引。製煉所、製練所、製錬。鹽素酸加里。鹽化加里。カリー。證據\n調。抵當證劵法と證劵法。西比利亞。西伯利亞。西伯利。西比利\n亞。シベリア。"
    expected={"延べ取引":2,"製錬":3,"製錬所":2,"塩素酸カリ":1,"塩化カリ":1,"カリー":1,"証拠調":1,"抵当証券法":1,"証券法":1,"シベリア":5}
    assert count20(raw)==oracle20(raw)==(Counter(expected),Counter({"証券法":1})),count20(raw)
    assert not count20("證據\n\n調")[0]
    assert not count20("カリーニン")[0]
    assert count20("西伯利亜")[0]["シベリア"]==1
    class Mock:
        def __init__(self,n,s):self.n=n;self.s=s
        def normalized_form(self):return self.n
        def surface(self):return self.s
        def begin(self):return 0
        def end(self):return len(self.s)
    for ch in OTA20_PRE:assert new_boundary20(ch+"ヲタ",1,Mock("おた","ヲタ"))=="おた"
    for t in ("事情","コト"):assert new_boundary20("色ニナ\n"+t,1,Mock("ニーナ","ニナ"))=="ニーナ"
    assert new_boundary20("色ニナ〓",1,Mock("ニーナ","ニナ"))=="ニーナ"
    for raw,pos,label,surface in [("ニーナさん",0,"ニーナ","ニーナ"),("おたさん",0,"おた","おた"),("甲ニナ\n事情",1,"ニーナ","ニナ"),("甲ヲタ",1,"おた","ヲタ")]:
        assert new_boundary20(raw,pos,Mock(label,surface)) is None
    BLOCKED.clear();OBSERVED.clear()
if __name__=="__main__":self_test()
