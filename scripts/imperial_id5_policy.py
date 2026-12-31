"""ID-0.5.0 candidate policy. Independently versioned; ID-0.4.0 stays immutable.

Evidence: source-context audit run 53009081227 (1890–1899).
Selected examples are diagnostic samples, not representative accuracy estimates.
Only candidate filtering and analysis-text spelling are changed; never raw records.
"""
from pathlib import Path
from imperial_runner import (
    BLOCKED, OBSERVED, ID3_RANK_ONLY, ID4_RANK_ONLY,
    SEARCH_WATCH as OLD_WATCH, WATCH as OLD_OBSERVE_WATCH, observe, stage_code as stage_id4,
    replace_once, serialize_counter, write_json,
)

VERSION = "ID-0.5.0"
CONTEXT_AUDIT_RUN = 53009081227

# Repeated discourse fragments, exact surface AND dictionary normalized form.
# No blanket rejection of katakana, older spellings, or personal names.
FORMS = frozenset("""
キマシテ キマシテハ コトニ サウ シタル シマシタ シマシテ
スルコトヲ ソレカラ ソレデ ソレハ ッタ テモ デゴザイマス トカ
ニナッテ ヘバ ヤウナ リマシテ ヲシテ
""".split())

# Ambiguous short forms must satisfy directly attested neighboring text.
# Keep genuine デモ/スト, names and other loanwords without these conditions.
PRECEDING = {
    ("クハ","クハ"): ("若",),
    ("ホ","ホ"): ("猶","尙","尚"),
    ("ジテ","ジテ"): tuple("信減生応應存轉転通變変長奉准"),
    ("シイ","シイ"): tuple("正宜甚苦悲夥新悉珍著詳"),
    ("スト","スト"): tuple("申来來出直興貸却致還損爲為"),
    ("アリ","アリ"): ("者","理","不足","電送"),
    ("デモ","デモ"): ("何","今日","日","何時","法律","現行法","辯護士","弁護士","人間","割方","解散","事業","問題","東京内","東京內"),
}
BOTH = {
    ("イト","イト"): (tuple("宜高危多善惡悪無難踈"), ("考","思","申","云","存","困")),
}
FOLLOWING = {
    ("持ち","持"): tuple("ツッチタ"),
    ("持","持"): tuple("ツッチタ"),
    ("矢張","矢張"): ("リ",),
}

# Exact lexical spellings verified in the audit. 錢 is the old form of
# 銭 (a monetary unit); do not delete it, even when tagged as a surname.
# Only the analysis copy changes; original text and speaker metadata remain.
SURFACES = {
    "臺灣":"台湾", "勸業銀行":"勧業銀行", "參事会":"参事会",
    "修正說":"修正説", "贊成":"賛成", "收入":"収入",
    "朗讀":"朗読", "鐡道":"鉄道",
}
# Isolated single-token and compound labels are retained for search;
# exclude only exact procedural/formula labels from agenda rankings.
ID5_RANK_ONLY = frozenset("""
ニナッテ居 付キマシテ 付キマシテハ 附キマシテ 附キマシテハ
例ヘバ 依リマシテ 夫レカラ 夫レデ 就キマシテ 居リマスカラ 居リマスガ
成ルベク 申上ゲ 異議ナシト 異議ナシト呼 矢張リ
書記官朗読 書記官朗讀 朗読 朗讀
""".split())
WATCH = FORMS | frozenset(k[0] for k in PRECEDING) | frozenset(k[0] for k in BOTH) | frozenset(k[0] for k in FOLLOWING)
SEARCH_WATCH = OLD_WATCH | WATCH | ID5_RANK_ONLY | frozenset(SURFACES) | frozenset(SURFACES.values()) | {"銭","錢","收","収","收入り","朗","公債","地租","銀行","鉄道","国立銀行"}

def observe_for_run(surface, label, pos, following="", preceding=""):
    if observe("ID-0.4.0", surface, label, pos, following, preceding):
        return True
    key = (label,surface)
    if label in WATCH and label not in OLD_OBSERVE_WATCH:
        OBSERVED[(label,surface,"/".join(pos))] += 1
    matched = label == surface and label in FORMS
    matched |= any(preceding.endswith(s) for s in PRECEDING.get(key,()))
    matched |= any(following.startswith(s) for s in FOLLOWING.get(key,()))
    if key in BOTH:
        left,right = BOTH[key]
        matched |= preceding.endswith(left) and following.startswith(right)
    if matched:
        BLOCKED[(label,surface,"/".join(pos))] += 1
    return bool(matched)

def stage_code(base: Path, target: Path, version: str):
    assert version == VERSION
    stage_id4(base,target,"ID-0.4.0")
    p = target/"trends_metrics.py"
    p.write_text(replace_once(p.read_text(encoding="utf-8"),
        "from imperial_runner import observe_for_run",
        "from imperial_id5_policy import observe_for_run"),encoding="utf-8")
    p = target/"trends_normalize.py"
    text = replace_once(p.read_text(encoding="utf-8"),
        "ANALYSIS_REVISION = 'ID-0.4.0'", "ANALYSIS_REVISION = 'ID-0.5.0'")
    text += "\n# ID-0.5.0 attested old spellings in analysis copy only\n"
    text += "ORTHOGRAPHY.update(str.maketrans({'錢':'銭'}))\n"
    text += "SURFACE_VARIANTS.update(" + repr(SURFACES) + ")\n"
    p.write_text(text,encoding="utf-8")
    p = target/"trends_stopwords.py"
    text = p.read_text(encoding="utf-8")
    text += "\n# ID-0.5.0 exact search-retained procedural phrases\nRANKING_STOP = RANKING_STOP | frozenset(" + repr(sorted(ID5_RANK_ONLY)) + ")\n"
    p.write_text(text,encoding="utf-8")
    p = target/"benchmark_trends_metrics.py"
    text = p.read_text(encoding="utf-8").replace("帝国議会独立研究 ID-0.4.0","帝国議会独立研究 ID-0.5.0")
    text = replace_once(text, '    detail={"version":1,',
        '    report["method"]+=" 1890～1899年の原典文脈監査に基づく完全一致・隣接文脈の候補抑制、旧字体の限定統一、議事進行語のランキング限定除外。"\n    detail={"version":1,')
    p.write_text(text,encoding="utf-8")

def self_test():
    assert observe_for_run("クハ","クハ",("名詞",),preceding="若")
    assert not observe_for_run("クハ","クハ",("名詞",),preceding="田")
    assert observe_for_run("デモ","デモ",("名詞",),preceding="法律")
    assert not observe_for_run("デモ","デモ",("名詞",),following="参加")
    assert observe_for_run("スト","スト",("名詞",),preceding="申")
    assert not observe_for_run("スト","スト",("名詞",),following="ライキ")
    assert observe_for_run("イト","イト",("名詞",),following="考ヘ",preceding="宜")
    assert not observe_for_run("イト","イト",("名詞",),following="氏")
    assert observe_for_run("ヲシテ","ヲシテ",("名詞",))
    for s in ("公債","地租","銀行","鉄道","銭","錢","收","朗"):
        assert not observe_for_run(s,s,("名詞",))
    BLOCKED.clear(); OBSERVED.clear()

if __name__ == "__main__":
    self_test()
