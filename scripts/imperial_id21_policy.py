"""ID-0.21.0: final narrow correction candidate; preserve frozen ID20 source series."""
from collections import Counter
from pathlib import Path
import os,re
import imperial_id20_policy as base20
from imperial_id20_policy import *
from imperial_runner import replace_once
VERSION="ID-0.21.0"
BASE20_BLOB="baa97d8ece85a9323a81bbbbfa96524ef9a62d95"
REVIEW_RUN=53241339629
AUDIT_SHA256="b0fcbfda3881a24cc6c8dcfd8b1f508b7a4168d2607c15f1f330b0925c7bbd27"
REVIEWED21=frozenset(("ニアル","ツニ","セシ","ガナイト","考ヘマシテ","居ルヤウナ"))
SCOPED21_NEW={1894:frozenset(("正隆",)),1895:frozenset(("府県参事",)),1904:frozenset(("善次",)),1909:frozenset(("貸し下",)),1916:frozenset(("民平",)),1921:frozenset(("衆議",)),1922:frozenset(("衆議",)),1935:frozenset(("田中祐四","溶鉱")),1938:frozenset(("豐","作料"))}
SCOPED21={y:base20.SCOPED20.get(y,frozenset())|SCOPED21_NEW.get(y,frozenset()) for y in sorted(set(base20.SCOPED20)|set(SCOPED21_NEW))}
NEW_RANK_ONLY=REVIEWED21
ID21_RANK_ONLY=base20.ID20_RANK_ONLY|REVIEWED21
def scoped_rank_only(year=None):
    if year is None:year=os.environ.get("IMPERIAL_RESEARCH_YEAR")
    return SCOPED21.get(int(year),frozenset()) if year else frozenset()
def global_extra_display_stop(w):
    return w in REVIEWED21 or base20.global_extra_display_stop(w)
def extra_display_stop(w,year=None):
    return w in scoped_rank_only(year) or global_extra_display_stop(w)
# Proper names are only restored when their own full literal is present.
# No blanket 善次 -> 安田善次郎 conversion; no generic 衆議院 token policy change.
# 田中祐四郎 is already part of the frozen ID15 oracle.
FULL21_VARIANTS={
    "楠本正隆":("楠本正隆",),
    "府県参事会":("府県参事会",),
    "安田善次郎":("安田善次郎",),
    "佐々木善次郎":("佐々木善次郎",),
    "関野善次郎":("関野善次郎",),
    "福田民平":("福田民平",),
    "貸下げ":("貸下げ","貸下ゲ","貸下ケ","貸下ス","貸下","貸シ下ゲ","貸シ下ケ","貸シ下ス","貸シ下","貸し下げ","貸し下"),
    "溶鉱炉":("溶鉱炉","熔鉱炉","鎔鉱炉"),
    "小作料":("小作料",),
}
FULL21=frozenset(FULL21_VARIANTS)
ID21_TERMS=FULL21
GLYPHS21=str.maketrans({"縣":"県","參":"参","參":"参","會":"会","關":"関","郞":"郎","鑛":"鉱","爐":"炉"})
def canonical21(body):return body.translate(GLYPHS21)
FIRST21={w:tuple(sorted({v[0] for v in vs})) for w,vs in FULL21_VARIANTS.items()}
RE21={w:re.compile("|".join(base20.base19.pattern(v) for v in sorted(set(vs),key=lambda v:(-len(v),v)))) for w,vs in FULL21_VARIANTS.items()}
# Separate raw-glyph regular-expression oracle (not canonical21 or RE21).
# Each character class corresponds to an explicitly attested historical variant.
RAW21={
    "楠本正隆":("楠","本","正","隆"),
    "府県参事会":("府","[縣県]","[參参參]","事","[會会]"),
    "安田善次郎":("安","田","善","次","[郞郎]"),
    "佐々木善次郎":("佐","々","木","善","次","[郞郎]"),
    "関野善次郎":("[關関]","野","善","次","[郞郎]"),
    "福田民平":("福","田","民","平"),
    "溶鉱炉":("[溶熔鎔]","[鑛鉱]","[爐炉]"),
    "小作料":("小","作","料"),
}
GAP21=r"(?:[ \t]*\r?\n[ \t]*)?"
ORACLE21={w:re.compile(GAP21.join(v)) for w,v in RAW21.items()}
# Bare 貸下 is itself attested as an independent nominal spelling (貸下問題).
# Count each start once, not twice for overlapping 貸下/貸下ゲ.
ORACLE21["貸下げ"]=re.compile("貸"+GAP21+r"(?:(?:[シし])"+GAP21+r")?下")
RAW_FIRST21={w:(("[關関]" if w=="関野善次郎" else "[溶熔鎔]" if w=="溶鉱炉" else w[0])) for w in ID21_TERMS}
RAW_FIRST21={w:re.compile(a) for w,a in RAW_FIRST21.items()}
def count21(body):
    b=canonical21(body);out=Counter()
    for w,rx in RE21.items():
        if not any(a in b for a in FIRST21[w]):continue
        n=sum(1 for _ in rx.finditer(b))
        if n:out[w]=n
    return out
def oracle21(body):
    out=Counter()
    for w,rx in ORACLE21.items():
        if not RAW_FIRST21[w].search(body):continue
        n=len({m.start() for m in rx.finditer(body)})
        if n:out[w]=n
    return out
PROTECTED_REVIEW=base20.PROTECTED_REVIEW|FULL21
PRESERVE21=base20.PRESERVE20|frozenset(("田中祐四郎","政府参考","証拠調","聴取","農商務","拓殖務","金鵄","搗き","桂","団体法","村々","告げ","冷や"))
SEARCH_WATCH=base20.SEARCH_WATCH|ID21_RANK_ONLY|FULL21|frozenset().union(*SCOPED21.values())|PRESERVE21
def apply21(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics):
    exact=count21(body)
    affected=(ID21_TERMS & counts.keys())|exact.keys()
    for w in affected:
        old=counts.pop(w,0)
        if old:diagnostics["id21_replaced_candidate_hits"]+=old
        lexical.pop(w,None);person_terms.pop(w,None);phrase_words.discard(w);name_protected.discard(w)
    if affected:
        for c in (nested,lexical_nested):
            for pair in list(c):
                if pair[0] in affected or pair[1] in affected:del c[pair]
    for w,n in exact.items():
        counts[w]=n;lexical[w]=n;phrase_words.add(w)
        diagnostics["id21_literal:"+w]+=n
def stage_code(base:Path,target:Path,version:str):
    assert version==VERSION
    base20.stage_code(base,target,base20.VERSION)
    p=target/"trends_normalize.py"
    s=replace_once(p.read_text(encoding="utf-8"),"ANALYSIS_REVISION = 'ID-0.20.0'","ANALYSIS_REVISION = 'ID-0.21.0'")
    s+="\n# ID21 verified full form protection\nPROTECTED = PROTECTED | frozenset("+repr(sorted(FULL21))+")\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_stopwords.py"
    s=p.read_text(encoding="utf-8")
    s+="\nfrom imperial_id21_policy import ID21_RANK_ONLY, extra_display_stop\nDISPLAY_ONLY_STOP = DISPLAY_ONLY_STOP | ID21_RANK_ONLY\nDISPLAY_RANKING_STOP = RANKING_STOP | DISPLAY_ONLY_STOP\ndef display_rankable(word):\n    return rankable(word) and word not in DISPLAY_ONLY_STOP and not extra_display_stop(word)\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_public.py"
    s=replace_once(p.read_text(encoding="utf-8"),"from imperial_id20_policy import extra_display_stop, scoped_rank_only","from imperial_id21_policy import extra_display_stop, scoped_rank_only")
    p.write_text(s,encoding="utf-8")
    p=target/"trends_metrics.py"
    s=replace_once(p.read_text(encoding="utf-8"),"from imperial_id20_policy import apply20, new_boundary20","from imperial_id20_policy import apply20, new_boundary20\nfrom imperial_id21_policy import apply21")
    anchor="            apply20(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics)"
    s=replace_once(s,anchor,anchor+"\n            apply21(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics)")
    p.write_text(s,encoding="utf-8")
    p=target/"benchmark_trends_metrics.py"
    s=p.read_text(encoding="utf-8").replace("帝国議会独立研究 ID-0.20.0","帝国議会独立研究 ID-0.21.0")
    s=replace_once(s,'    detail={"version":1,','    report["method"]+=" ID-0.21.0は17枠の追加順位限定抑制と原文完全語9種類の独立照合。"+chr(10)\n    detail={"version":1,')
    p.write_text(s,encoding="utf-8")
def self_test():
    base20.self_test()
    assert len(REVIEWED21)==6 and sum(map(len,SCOPED21_NEW.values()))==11
    assert not REVIEWED21 & base20.ID20_RANK_ONLY
    assert all(not SCOPED21_NEW[y] & base20.SCOPED20.get(y,frozenset()) for y in SCOPED21_NEW)
    assert not FULL21 & (ID20_TERMS|ID19_TERMS|ID18_TERMS|ID17_TERMS|ID16_TERMS|RESTORE_TERMS|HISTORY_TERMS|LITERAL_TERMS)
    assert all(not global_extra_display_stop(w) for w in FULL21|PRESERVE21 if w not in base20.ID20_RANK_ONLY and not base20.global_extra_display_stop(w))
    for y,ws in SCOPED21_NEW.items():
        assert all(extra_display_stop(w,y) for w in ws)
    assert not extra_display_stop("善次",1905) and not extra_display_stop("豐",1937)
    raw="楠本正隆。府縣參事\n會。安田善次郞、佐々木善次郎、關野善次郞。福田民平。貸下ゲ、貸下問題、貸シ下、貸し下げ。熔鑛爐・鎔鉱炉。小作料、永小作料。善次、正隆、溶鉱、作料。田中祐四郞。"
    expected=Counter({"楠本正隆":1,"府県参事会":1,"安田善次郎":1,"佐々木善次郎":1,"関野善次郎":1,"福田民平":1,"貸下げ":4,"溶鉱炉":2,"小作料":2})
    assert count21(raw)==oracle21(raw)==expected,(count21(raw),oracle21(raw))
    assert not count21("府縣參事\n\n會。善次。正隆。作料。溶鉱。")
    assert not oracle21("府縣參事\n\n會。善次。正隆。作料。溶鉱。")
if __name__=="__main__":self_test()
