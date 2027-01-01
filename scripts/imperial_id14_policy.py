"""ID-0.14.0 — review ID-0.13.1's complete 5,800 feature slots.
Restore attested historical labels from exact source spelling and keep
remaining phrase fragments out of rankings, without deleting search data.
"""
from collections import Counter
from pathlib import Path
from itertools import product
import imperial_id131_policy as base131
from imperial_id131_policy import *
from imperial_runner import replace_once

VERSION="ID-0.14.0"
BASE131_BLOB="8b45d6f0011fd345e7ec4e1f824d8d04604d4146"
REVIEW_RUN=53126590049
NEW_GLYPHS={"覽":"覧","册":"冊","錄":"録","德":"徳","釀":"醸","滯":"滞","絕":"絶","恆":"恒","壯":"壮"}
ORTHOGRAPHY={**base131.ORTHOGRAPHY,**NEW_GLYPHS}
# 優先する検索・表示ラベル。完全一致語の置換に限定し、原文は変更しない。
HISTORY_TERMS=frozenset(("欧州","博覧会","展覧会"))
HISTORY_SURFACES={"欧羅巴":"欧州","欧洲":"欧州","ヨーロッパ":"欧州","色ミナ":"色々ナ"}
HISTORY_VARIANTS={
    "欧州":("欧州","欧洲","歐州","歐洲","欧羅巴","歐羅巴","ヨーロッパ"),
    "博覧会":tuple("博"+a+b for a,b in product("覽覧","會会")),
    "展覧会":tuple("展"+a+b for a,b in product("覽覧","會会")),
}
HISTORY_REPLACED=frozenset(x for v in HISTORY_VARIANTS.values() for x in v)
NEW_RANK_ONLY=frozenset("""
アリ ガアツテ スルハ 笑声起ル トナレバ スルノ ケタル 参照ノタメ玆 載錄ス 載録ス
シタモノト 是マデノ ムヲ得ズ 幾分カ 呼フモノアリ ヤト スレハ 尋ネノ 製造者ハ
ヒマスカラ センコトヲ 貫ヒタイト イマ デアラウト シマスレバ ンレハ ハ矢張 勅令ハ
リ別册及 リ別冊及 組合ハ 随ヒマシテ 隨ヒマシテ 行キタイト トシテノ 付キマ
羅 巴 羅巴 覽会 覧会 册及 冊及 別册及 別冊及 イロ ミナ 色ミナ 色々ナ 色々
成立伝 原案通 説明申 山本書記官朗読 受け 仕舞い 持ち 収め 勝ち
""".split())
# Normalize old exclusions in the same glyph system; do not inadvertently
# re-admit 隨ヒマシテ -> 随ヒマシテ as happened in the previous version.
PREVIOUS_DISPLAY=frozenset().union(ID3_RANK_ONLY,ID4_RANK_ONLY,ID5_RANK_ONLY,ID6_RANK_ONLY,
    ID7_RANK_ONLY,ID8_RANK_ONLY,ID9_RANK_ONLY,ID10_RANK_ONLY,ID11_RANK_ONLY,ID12_RANK_ONLY,
    base131.ID13_RANK_ONLY)
TRANSLATED_STOPS=frozenset(w.translate(str.maketrans(ORTHOGRAPHY)) for w in PREVIOUS_DISPLAY)-PREVIOUS_DISPLAY
PROTECTED_REVIEW=base131.PROTECTED_REVIEW|HISTORY_TERMS
ID14_RANK_ONLY=base131.ID13_RANK_ONLY|NEW_RANK_ONLY|(TRANSLATED_STOPS-PROTECTED_REVIEW)
SEARCH_WATCH=base131.SEARCH_WATCH|ID14_RANK_ONLY|HISTORY_REPLACED|PROTECTED_REVIEW

def extra_display_stop(word):
    if word in PROTECTED_REVIEW:return False
    return word in ID14_RANK_ONLY or base131.extra_display_stop(word)

def history_literal_counts(modern):
    # This receives analysis-only text after glyph/surface normalization.
    return Counter({w:n for w in HISTORY_TERMS if (n:=modern.count(w))})

def apply_history_literals(modern,counts,nested,lexical,lexical_nested,phrase_words,person_terms,diagnostics):
    exact=history_literal_counts(modern)
    prior=HISTORY_REPLACED & counts.keys()
    if not exact and not prior:return
    # Replace, never add on top of morphology counts for the same concept.
    for label in HISTORY_REPLACED:
        dropped=counts.pop(label,0)
        if dropped:diagnostics["id14_replaced_candidate_hits"]+=dropped
        lexical.pop(label,None)
        person_terms.pop(label,None)
        phrase_words.discard(label)
    for c in (nested,lexical_nested):
        for pair in list(c):
            if pair[0] in HISTORY_REPLACED or pair[1] in HISTORY_REPLACED:
                del c[pair]
    for w,n in exact.items():
        counts[w]=n
        lexical[w]=n
        phrase_words.add(w)
        diagnostics["id14_literal:"+w]+=n

def stage_code(base:Path,target:Path,version:str):
    assert version==VERSION
    base131.stage_code(base,target,base131.VERSION)
    p=target/"trends_normalize.py"
    s=replace_once(p.read_text(encoding="utf-8"),"ANALYSIS_REVISION = 'ID-0.13.1'","ANALYSIS_REVISION = 'ID-0.14.0'")
    s+="\n# ID-0.14.0 evidence-attested glyph and phrase forms, analysis text only\nORTHOGRAPHY.update(str.maketrans("+repr(NEW_GLYPHS)+"))\nSURFACE_VARIANTS.update("+repr(HISTORY_SURFACES)+")\nPROTECTED = PROTECTED | frozenset("+repr(sorted(HISTORY_TERMS))+")\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_stopwords.py"
    s=p.read_text(encoding="utf-8")
    s+="\nfrom imperial_id14_policy import ID14_RANK_ONLY, extra_display_stop\nDISPLAY_ONLY_STOP = DISPLAY_ONLY_STOP | ID14_RANK_ONLY\nDISPLAY_RANKING_STOP = RANKING_STOP | DISPLAY_ONLY_STOP\ndef display_rankable(word):\n    return rankable(word) and word not in DISPLAY_ONLY_STOP and not extra_display_stop(word)\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_public.py"
    s=replace_once(p.read_text(encoding="utf-8"),"from imperial_id13_policy import extra_display_stop","from imperial_id14_policy import extra_display_stop")
    p.write_text(s,encoding="utf-8")
    p=target/"trends_metrics.py"
    s=replace_once(p.read_text(encoding="utf-8"),"from imperial_id12_policy import apply_literal_counts","from imperial_id12_policy import apply_literal_counts\nfrom imperial_id14_policy import apply_history_literals")
    anchor="            apply_literal_counts(modern,counts,nested,lexical,lexical_nested,phrase_words,person_terms,diagnostics)"
    s=replace_once(s,anchor,anchor+"\n            apply_history_literals(modern,counts,nested,lexical,lexical_nested,phrase_words,person_terms,diagnostics)")
    p.write_text(s,encoding="utf-8")
    p=target/"benchmark_trends_metrics.py"
    s=p.read_text(encoding="utf-8").replace("帝国議会独立研究 ID-0.13.1","帝国議会独立研究 ID-0.14.0")
    s=replace_once(s,'    detail={"version":1,','    report["method"]+=" ID-0.14.0は欧羅巴・欧洲等を欧州に、博覽會・展覽會を博覧会・展覧会に統一して原文表記と照合した出現数で候補を置換する。色ミナは分析用のみ色々ナへ統一する。単独の羅・巴・覧会、残存する文法断片等は表示順位だけから外す。人名・原典・検索用の非対象語彙は維持する。"\n    detail={"version":1,')
    p.write_text(s,encoding="utf-8")

def self_test():
    base131.self_test()
    assert not ID14_RANK_ONLY & PROTECTED_REVIEW
    assert all(extra_display_stop(w) for w in ("随ヒマシテ","隨ヒマシテ","羅巴","羅","巴","覽会","覧会","色ミナ","色々ナ","イロ","付キマ","册及","冊及"))
    assert all(not extra_display_stop(w) for w in ("欧州","博覧会","展覧会","ビール","普通選挙","羅津","台湾","樟","大東亜","キリスト","臨時軍事費"))
    text="歐羅巴・欧洲・欧州・ヨーロッパ・博覽會・展覽會・色ミナ".translate(str.maketrans({"歐":"欧","會":"会",**NEW_GLYPHS}))
    for a,b in HISTORY_SURFACES.items():text=text.replace(a,b)
    assert text=="欧州・欧州・欧州・欧州・博覧会・展覧会・色々ナ",text
    c=Counter({"欧州":9,"欧洲":2,"歐羅巴":3,"博覧会":1,"羅":2,"銀行":3}); n=Counter({("欧州","欧州諸国"):2,("銀行","銀行法"):1})
    l=Counter(c);ln=Counter(n);phrases=set(c);persons=Counter({"羅":1});d=Counter()
    apply_history_literals(text,c,n,l,ln,phrases,persons,d)
    assert c==Counter({"欧州":4,"博覧会":1,"展覧会":1,"羅":2,"銀行":3}),c
    assert n=={("銀行","銀行法"):1} and persons=={"羅":1}
    assert all(d["id14_literal:"+w]==c[w] for w in HISTORY_TERMS)
    BLOCKED.clear();OBSERVED.clear()

if __name__=="__main__":self_test()
