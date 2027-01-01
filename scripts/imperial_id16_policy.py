"""ID-0.16.0 — editorial audit of 86 new feature slots.

Preserve the ID-0.15.0 tokenizer, baseline, source archive and name metadata.
Add only exact display exclusions and source-attested full terms. Suppress
富士 only inside verified explicit personal-name spellings, not geography.
"""
from collections import Counter
from itertools import product
from pathlib import Path
import re
import imperial_id15_policy as base15
from imperial_id15_policy import *
from imperial_runner import replace_once

VERSION="ID-0.16.0"
BASE15_BLOB="edce18d902f7829724001ff32b92fbc75e430786"
REVIEW_RUN=53140182362
GRAMMAR16=frozenset("別段 ジマスル 時分 這入 願意 承ハッテ ンレ 右建議 衛君 ウナ".split())
FRAGMENTS16=frozenset("公望 粗製樟 養蚕実行".split())
# Exact variants only; retain original candidate labels in the search index.
OLD_GLYPHS16={"蚕":"蠶","実":"實","会":"會"}
def spellings16(w):
    return tuple(sorted(set("".join(p) for p in product(*[(c,OLD_GLYPHS16[c]) if c in OLD_GLYPHS16 else (c,) for c in w]))))
FULL16=frozenset(("西園寺公望","養蚕実行組合","鈴木商店","実業同志会","積極政策"))
PERSON16=frozenset(("西園寺公望",))
VARIANTS16={w:spellings16(w) for w in FULL16}
ALIAS16=frozenset(v for w,vs in VARIANTS16.items() for v in vs if v!=w)|frozenset(w for v in FRAGMENTS16 for w in spellings16(v) if w!=v)
NEW_RANK_ONLY=GRAMMAR16|FRAGMENTS16|ALIAS16
ID16_RANK_ONLY=base15.ID15_RANK_ONLY|NEW_RANK_ONLY
ID16_TERMS=FULL16|frozenset(("富士",))
PRESERVE16=frozenset("富士 富士山 富士川 岡山 子爵 商店 実業 積極 建議 建議案".split())
PROTECTED_REVIEW=base15.PROTECTED_REVIEW|ID16_TERMS
SEARCH_WATCH=base15.SEARCH_WATCH|ID16_RANK_ONLY|ID16_TERMS|PRESERVE16
# Explicit audited complete names; the two OCR shapes are used only for
# contextual suppression and are NOT reassigned to a named person.
FUJI_NAMES=tuple(sorted(("鈴木富士彌","鈴木富士弥","大鳥富士太郞","大鳥富士太郎","鈴本富士彌君","鈴木富士濶君"),key=lambda x:(-len(x),x)))
FUJI_NAME_ORACLE=re.compile("|".join(re.escape(v) for v in FUJI_NAMES))
FULL_ORACLE16={w:re.compile("|".join(re.escape(v) for v in sorted(vs,key=lambda v:(-len(v),v)))) for w,vs in VARIANTS16.items()}

def extra_display_stop(w):
    if w in ID16_TERMS:return False
    if w in ID16_RANK_ONLY:return True
    return base15.extra_display_stop(w)

def count16(body):
    exact=Counter()
    for w,vs in VARIANTS16.items():
        n=sum(body.count(v) for v in vs)
        if n:exact[w]=n
    total=body.count("富士")
    removed=sum(body.count(v) for v in FUJI_NAMES) if total else 0
    assert 0<=removed<=total
    if total>removed:exact["富士"]=total-removed
    return exact,total,removed

def oracle16(body):
    # Independent span oracle: only disallow an occurrence whose exact
    # character span sits inside one of the source-attested complete names.
    exact=Counter({w:n for w,p in FULL_ORACLE16.items() if (n:=sum(1 for _ in p.finditer(body)))})
    hits=list(re.finditer("富士",body))
    marked=list(FUJI_NAME_ORACLE.finditer(body)) if hits else []
    removed=sum(any(n.start()<=f.start() and f.end()<=n.end() for n in marked) for f in hits)
    if len(hits)>removed:exact["富士"]=len(hits)-removed
    return exact,len(hits),removed

def apply16(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics):
    exact,total,removed=count16(body)
    if total:diagnostics["id16_fuji_raw_total"]+=total
    if removed:diagnostics["id16_fuji_name_fragment_removed"]+=removed
    affected=(ID16_TERMS & counts.keys())|exact.keys()
    if not affected:return
    # Replacement, not adding exact source counts to existing morphology.
    for w in affected:
        dropped=counts.pop(w,0)
        if dropped:diagnostics["id16_replaced_candidate_hits"]+=dropped
        lexical.pop(w,None);person_terms.pop(w,None)
        phrase_words.discard(w);name_protected.discard(w)
    for c in (nested,lexical_nested):
        for pair in list(c):
            if pair[0] in affected or pair[1] in affected:del c[pair]
    for w,n in exact.items():
        counts[w]=n;lexical[w]=n;phrase_words.add(w)
        if w in PERSON16:person_terms[w]=n;name_protected.add(w)
        diagnostics["id16_literal:"+w]+=n

def stage_code(base:Path,target:Path,version:str):
    assert version==VERSION
    base15.stage_code(base,target,base15.VERSION)
    p=target/"trends_normalize.py"
    s=replace_once(p.read_text(encoding="utf-8"),"ANALYSIS_REVISION = 'ID-0.15.0'","ANALYSIS_REVISION = 'ID-0.16.0'")
    s+="\n# ID-0.16.0: protect exact full terms and contextual Fuji counts\nPROTECTED = PROTECTED | frozenset("+repr(sorted(ID16_TERMS))+")\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_stopwords.py"
    s=p.read_text(encoding="utf-8")
    s+="\nfrom imperial_id16_policy import ID16_RANK_ONLY, extra_display_stop\nDISPLAY_ONLY_STOP = DISPLAY_ONLY_STOP | ID16_RANK_ONLY\nDISPLAY_RANKING_STOP = RANKING_STOP | DISPLAY_ONLY_STOP\ndef display_rankable(word):\n    return rankable(word) and word not in DISPLAY_ONLY_STOP and not extra_display_stop(word)\n"
    p.write_text(s,encoding="utf-8")
    p=target/"trends_public.py"
    s=replace_once(p.read_text(encoding="utf-8"),"from imperial_id15_policy import extra_display_stop","from imperial_id16_policy import extra_display_stop")
    p.write_text(s,encoding="utf-8")
    p=target/"trends_metrics.py"
    s=replace_once(p.read_text(encoding="utf-8"),"from imperial_id15_policy import apply_restore","from imperial_id15_policy import apply_restore\nfrom imperial_id16_policy import apply16")
    anchor="            apply_restore(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics)"
    s=replace_once(s,anchor,anchor+"\n            apply16(body,counts,nested,lexical,lexical_nested,phrase_words,person_terms,name_protected,diagnostics)")
    p.write_text(s,encoding="utf-8")
    p=target/"benchmark_trends_metrics.py"
    s=p.read_text(encoding="utf-8").replace("帝国議会独立研究 ID-0.15.0","帝国議会独立研究 ID-0.16.0")
    s=replace_once(s,'    detail={"version":1,','    report["method"]+=" ID-0.16.0は新規浮上86枠の原文確認に基づき、定型句・動詞断片・不完全人名を順位表示から除外し、西園寺公望・養蚕実行組合・鈴木商店・実業同志会・積極政策の完全表記を原文照合で置換する。富士は検証した完全人名内だけを除き、地名等の実語を保持する。分母・原文・既存復元語は変更しない。"\n    detail={"version":1,')
    p.write_text(s,encoding="utf-8")

def self_test():
    base15.self_test()
    assert len(GRAMMAR16|FRAGMENTS16)==13
    assert not ID16_RANK_ONLY & PROTECTED_REVIEW
    assert not ID16_RANK_ONLY & PRESERVE16
    assert all(extra_display_stop(w) for w in NEW_RANK_ONLY)
    assert all(not extra_display_stop(w) for w in ID16_TERMS|PRESERVE16|PROTECTED_REVIEW)
    text="西園寺公望。養蠶實行組合、養蚕実行組合。鈴木商店、實業同志會、積極政策。鈴木富士彌君、大鳥富士太郞君、鈴木富士弥君、鈴本富士彌君、鈴木富士濶君。富士山、富士川、富士。"
    e,total,removed=count16(text)
    assert (e,total,removed)==oracle16(text)
    assert total==8 and removed==5 and e==Counter({"西園寺公望":1,"養蚕実行組合":2,"鈴木商店":1,"実業同志会":1,"積極政策":1,"富士":3})
    c=Counter({"鈴木富士弥":2,"富士":99,"鈴木商店":8,"公望":4,"銀行":9})
    n=Counter({("富士","鈴木富士弥"):1,("銀行","銀行法"):1})
    lex=Counter(c);ln=Counter(n);phr=set(c);pe=Counter({"鈴木富士弥":2,"富士":30});np=set(pe);d=Counter()
    apply16(text,c,n,lex,ln,phr,pe,np,d)
    assert c["富士"]==3 and c["公望"]==4 and c["鈴木富士弥"]==2 and c["鈴木商店"]==1
    assert pe["鈴木富士弥"]==2 and pe["西園寺公望"]==1 and pe["富士"]==0
    assert n=={("銀行","銀行法"):1} and d["id16_fuji_name_fragment_removed"]==5
    # No true independent Fuji in a name-only speech; do not delete the name.
    apply16("鈴木富士彌君",c,n,lex,ln,phr,pe,np,d)
    assert "富士" not in c and c["鈴木富士弥"]==2
    BLOCKED.clear();OBSERVED.clear()
if __name__=="__main__":self_test()
