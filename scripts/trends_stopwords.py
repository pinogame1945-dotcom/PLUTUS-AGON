"""Revision 5: separate search retention, compound construction and agenda rank.

Pure discourse/procedure noise is removed from aggregate terms, but never
from the baseline token denominator. Only the small, unambiguous boundary
list prevents accidental adjacent-noun compounds. Substrings are NOT banned.

General procedural/institutional labels remain searchable with their original
counts, but are omitted from default agenda rankings and entity top lists.
No statistical frequency-only rule removes substantive policy concepts.
Broad categories and generic compounds remain searchable but not default highlights.
"""
# Fillers and deictic expressions that are not topical constituents. Match
# the normalized *morpheme*, never arbitrary character prefixes/suffixes.
BOUNDARY_FILLERS = frozenset("""
いま 今度 今迄 今まで 此迄 これ迄 これまで 只今 ただ今
大体 大體 御存知 御存じ ご存知 ご存じ 御覧 ご覧
""".split())

# Standalone exact labels. Preserve e.g. 全部改正, 段階的撤廃,
# 次年度予算, 会計年度任用職員, and any specific legislative name.
HARD_NOISE = BOUNDARY_FILLERS | frozenset("""
次第 従来 從來 最近 全部 同時 相当 答え お答 ご答え
事情 方面 方法 中心 結局 結論 殆ど ほとんど 若干 自体 限り
概ね おおむね その後 其後 そのまま いま一度 今一度 大部分 大半
現時点 時点 時期 期間 初め 以降 当面 従来通り 今迄通り
来年度 來年度 前年度 今年度 翌年度 次年度 新年度 当年度
年度内 年度末 初年度 来月 來月 前回 一昨年 昨今 日頃 日ごろ
常日頃 先刻 先年 今次 此度 この度 このたび 当時 當時
御意向 ご意向 お考え 御考え 御考 御了承 ご了承 御理解 ご理解
御返事 お返事 御返答 お返答 御礼 お礼 御存念 申し訳
積もり つもり 気持ち 心配 感じ 遣り方 やり方
問題点 言葉 実情 実態 現実 範囲 一定 適当 本来
拍手 登壇 退壇 退場 入場 散会時刻 開議 開議時刻
議事日程 議事整理 質疑終了 質疑終局 速記中止 速記再開
箇月 カ月 ケ月 ヶ月 トン キロ メートル パーセント
""".split())

# The previous generic list hid two substantive topics entirely, preventing
# searches such as the long-run shift from 公害 to 環境. Restore exact labels,
# not broad categories merely by frequency.
RESTORED_TOPICS = frozenset({"環境","情報"})

# Generic institutional roles, procedural documents and vague descriptions:
# these are real terms and remain in word search/details and denominators.
# A full specific title is NOT excluded (e.g. 中央教育審議会,
# 宗教法人法改正案, 収支報告書, 医療関係者).
# Broad substantive topics restored in v4: rank their specific subtopics by
# default, but retain exact-label counts for historical search and detail.
BROAD_TOPICS = RESTORED_TOPICS

# Audit-confirmed generic compounds that v4 unintentionally dropped. Keep
# search/details, but avoid letting these generic phrases dominate highlights.
COMPOUND_RANK_STOP = frozenset("""
現実問題 相当程度 実態把握 一定程度 事情聴取 対前年度 前年度比 対前年度比
来年度以降 実施時期 制度自体 政府自体 対象範囲 実情調査 調査方法
法律自体 一定割合 相当量 相当数 相当額 トン程度 箇月前 箇月半 箇月程度
年度末現在 前年度当初 全部改正
""".split())

RANKING_STOP = BROAD_TOPICS | COMPOUND_RANK_STOP | frozenset("""
法律案 改正案 修正案 改正法案 改正法律案 法改正 法改正案
法律改正 関連法案 一部改正案 両法案 現行法
報告書 調査報告書 審査報告書 委員会報告書 同報告書 答申
審議会 協議会 調査会 理事会 専門委員会 常任委員会
事務当局 当局 事務所 局長 審議官 事務官 政務次官
関係者 当事者 専門家 有識者 責任者 管理者
段階 大規模 小規模 方向 方式 事項 仕組み
処理 事務 調整 考慮 配慮 要望 要請
""".split())


def content_term(word):
    return word not in HARD_NOISE


def rankable(word):
    return content_term(word) and word not in RANKING_STOP


def boundary_filler(*forms):
    return any(form in BOUNDARY_FILLERS for form in forms)
