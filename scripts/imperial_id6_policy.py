"""ID-0.6.0: integrated 1890–1909 source-context refinement.
Evidence: run 53013584481, 20 years, 65 retained labels, 2,528 selected
source utterances. Earlier versions and original archives remain immutable.
Context samples are nonrandom, so no accuracy claim is made.
"""
from pathlib import Path
import imperial_id5_policy as previous
from imperial_runner import WATCH as BASE_WATCH, replace_once

VERSION="ID-0.6.0"
CONTEXT_AUDIT_RUN=53013584481
BLOCKED=previous.BLOCKED
OBSERVED=previous.OBSERVED
ID3_RANK_ONLY=previous.ID3_RANK_ONLY
ID4_RANK_ONLY=previous.ID4_RANK_ONLY
ID5_RANK_ONLY=previous.ID5_RANK_ONLY
serialize_counter=previous.serialize_counter
write_json=previous.write_json

# Unambiguous discourse forms in source excerpts. Require exact normalized
# label and surface form; do not reject all katakana or suffix-shaped words.
FORMS=frozenset("""
サウシテ リマスガ ヒマスガ コトガ ソレヲ チヨット ソレデハ
スルニ モノヲ モノガ ノタメニ キマス デゴザリマス トハ
マセヌ リマシタ リマスカラ リマセヌ ジマス
""".split())

# Preserve ambiguous short labels, and only suppress directly attested
# neighboring forms. In particular ホ井 is a name occurrence in the audit.
PRECEDING={
    ("ケテ","ケテ"):tuple("設受預付附授著着"),
    ("ケル","ケル"):tuple("於設受付附授"),
    ("クト","クト"):tuple("置行往開聞除"),
    ("ヒタイ","ヒタイ"):tuple("伺貰貫願問"),
    ("ヘル","ヘル"):tuple("考聞"),
    ("シク","シク"):tuple("宜乏正恭少等"),
    ("ラバ","ラバ"):("然",),
    ("リニ","リニ"):tuple("通代假仮造猥"),
    ("ジテ","ジテ"):tuple("論免辯弁投斷断感任講映"),
    ("ホ","ホ"):("仍",),
    ("マス","マス"):("申上ゲ","申上ケ","感ジ","出テ來","出テ来","テ來","テ来","用井"),
    ("アリ","アリ"):("通牒","観","觀","事実","事實","必要","濃淡","數棟","数棟"),
}
BOTH={
    ("イト","イト"):(("良","重","安","小","面白","難","敷","宜","高","多","善","悪","惡","無"),("云","思","考","申","言","心得","見做")),
    ("スト","スト"):(tuple("要課許移定消起命歸帰洩乱亂增増示願返"),("云","言","申")),
    ("ナイト","ナイト"):(("出來","出来","差支","相違","関係","關係","居"),("云","思","考","言")),
}
# Residual grammatical デモ is still common. Never blanket-stop the label:
# later Diets can discuss actual demonstrations. Pairs below come from the
# audit (not a one-sided rule matching arbitrary nouns or political words).
DEMO_PAIRS=(
    (("者",),("英學","英学")),
    (("圓","円"),("貳百","二百","參百","参百")),
    (("所",),("二百七十五",)),
    (("国","國"),("喧マシ",)),
    (("是",),("学生","學生")),
    (("人",),("派遣",)),
    (("武藏","武蔵","常陸"),("、常陸","、、下野","、下野")),
    (("沖繩","沖縄","大島"),("出來ル","出来ル")),
)
# These confirmed one-to-one old/new glyphs affect analysis text only, not
# speaker names in source metadata. Preserve historical institutional names
# (大藏省 -> 大蔵省, never 財務省) and monetary terms.
ORTHOGRAPHY=dict(zip("當鑛內藏囘擴奬勵收","当鉱内蔵回拡奨励収",strict=True))
# Search-retained exact formula labels. Do not gate 收 at the token level:
# its real compounds include 収用, 収穫, 収益, 買収 and 収容.
# 矢張 may also be a surname; exclude only this exact agenda rank label.
ID6_RANK_ONLY=frozenset("""
於ケル 対シテハ 已ムヲ得 申上ゲマス 積リデアリマス 矢張 收 収 囘 回
""".split())

WATCH=FORMS|frozenset(k[0] for k in PRECEDING)|frozenset(k[0] for k in BOTH)|{"デモ"}
SEARCH_WATCH=previous.SEARCH_WATCH|WATCH|ID6_RANK_ONLY|{
    "抵当","抵當","抵当権","抵當権","鉱業","鑛業","鉱山","鑛山","大蔵","大藏",
    "大蔵省","大藏省","内地","內地","拡張","擴張","奨励","奬勵","回付","囘付","収入","收入",
    "収益","收益","収穫","收穫","収用","收用","買収","買收","収容","收容","煙草","烟草","タバコ",
    "鉄道財団","耕地整理","刑法","会社","財団","朗"
}
def observe_for_run(surface,label,pos,following="",preceding=""):
    if previous.observe_for_run(surface,label,pos,following,preceding):return True
    key=(label,surface)
    if label in WATCH and label not in previous.WATCH and label not in BASE_WATCH:
        OBSERVED[(label,surface,"/".join(pos))]+=1
    hit=label==surface and label in FORMS
    hit|=any(preceding.endswith(x) for x in PRECEDING.get(key,()))
    if key in BOTH:
        left,right=BOTH[key]
        hit|=preceding.endswith(left) and following.startswith(right)
    if key==("デモ","デモ"):
        hit|=any(preceding.endswith(left) and following.startswith(right) for left,right in DEMO_PAIRS)
        # "Xデモ何デモ" is the attested grammatical coordination form.
        hit|=following.startswith(("何デモ","何でも"))
    if hit:
        BLOCKED[(label,surface,"/".join(pos))]+=1
    return bool(hit)

def stage_code(base:Path,target:Path,version:str):
    assert version==VERSION
    previous.stage_code(base,target,previous.VERSION)
    p=target/"trends_metrics.py"
    p.write_text(replace_once(p.read_text(encoding="utf-8"),
        "from imperial_id5_policy import observe_for_run","from imperial_id6_policy import observe_for_run"),encoding="utf-8")
    p=target/"trends_normalize.py"
    text=replace_once(p.read_text(encoding="utf-8"),"ANALYSIS_REVISION = 'ID-0.5.0'","ANALYSIS_REVISION = 'ID-0.6.0'")
    text+="\n# ID-0.6.0 20-year attested one-to-one glyph equivalences\nORTHOGRAPHY.update(str.maketrans("+repr(ORTHOGRAPHY)+"))\n"
    p.write_text(text,encoding="utf-8")
    p=target/"trends_stopwords.py"
    text=p.read_text(encoding="utf-8")
    text+="\n# ID-0.6.0 search-retained agenda exclusions\nRANKING_STOP = RANKING_STOP | frozenset("+repr(sorted(ID6_RANK_ONLY))+")\n"
    p.write_text(text,encoding="utf-8")
    p=target/"benchmark_trends_metrics.py"
    text=p.read_text(encoding="utf-8").replace("帝国議会独立研究 ID-0.5.0","帝国議会独立研究 ID-0.6.0")
    text=replace_once(text,'    detail={"version":1,',
        '    report["method"]+=" 1890～1909年の原典監査を統合。文語断片の表層・隣接文脈抑制、旧字体一対一対応、議事語のランキング限定除外。20年同一版・同一原文で再集計する。"\n    detail={"version":1,')
    p.write_text(text,encoding="utf-8")

def self_test():
    previous.self_test()
    pos=("名詞",)
    for s in FORMS:assert observe_for_run(s,s,pos)
    for s,p in (("ケル","於"),("ヒタイ","伺"),("ホ","仍"),("マス","申上ゲ"),("スト","要")):
        right="云フ" if s=="スト" else ""
        assert observe_for_run(s,s,pos,following=right,preceding=p)
    assert observe_for_run("デモ","デモ",pos,following="出来ル",preceding="沖縄")
    assert observe_for_run("デモ","デモ",pos,following="何デモ")
    assert observe_for_run("ナイト","ナイト",pos,following="云フ",preceding="出来")
    assert not observe_for_run("ヒタイ","ヒタイ",pos,following="ノ傷")
    assert not observe_for_run("マス","マス",pos,following="ノ漁業")
    assert not observe_for_run("ホ","ホ",pos,following="井善四郎")
    assert not observe_for_run("デモ","デモ",pos,following="参加")
    assert not observe_for_run("スト","スト",pos,following="ライキ")
    assert not observe_for_run("ナイト","ナイト",pos,following="クラブ")
    for s in ("タバコ","銭","収","収用","朗","抵当","鉱業","大蔵省","銀行","公債","地租","鉄道"):
        assert not observe_for_run(s,s,pos)
    assert "朗" not in ID6_RANK_ONLY and "タバコ" not in ID6_RANK_ONLY and "デモ" not in ID6_RANK_ONLY
    assert "抵當権・鑛山・大藏省・收穫・奬勵・內地".translate(str.maketrans(ORTHOGRAPHY))=="抵当権・鉱山・大蔵省・収穫・奨励・内地"
    BLOCKED.clear();OBSERVED.clear()

if __name__=="__main__":self_test()
