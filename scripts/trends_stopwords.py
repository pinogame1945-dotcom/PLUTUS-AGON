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


# v6 reviewed rank-only additions; exact full labels, never a substring gate.
AUDITED_RANK_ONLY = frozenset("""
さっき そう はじめ ゆえん 一々 一回 一度 一生懸命 一緒 一言 一遍 丁目
両方 中身 了承 了解 云々 互い 五月 今般 他方 以内 以来 仰せ
伺い 何事 何回 何度 例え 入り 勘案 十七条 十人 十八条 取り 号台風
号条約 各方面 向こう 因み 多少 如何 始め 年内 幾つ 幾ら 御免 御手元
御自身 御苦労 所存 減らし 目下 私自身 積み 箇国 箇年 箇所 箇月単位 納得
繋ぎ 聞き 自ら 自身 触れ 詰め 辺り 鋭意 いも かぎ かさ かり
けい さけ しま せん たこ つくり はり ばか ひも ます まち もち
もん 一時 一面 三条 上げ 両党 両院 乗り 予想 五条 仕方 付け
代わり 休み 伝え 何分 全面的 八条 具合 出し 割れ 効果的 動き 去年
参考 取り纏め 各党 各国 各社 各般 合わせ 合理的 四条 売り 学び 定め
実質的 寄せ 年次 引き 御客様 御母様 想像 意向 意図 所見 払い 技術的
投げ 抜本的 捌き 改め 普通 替え 最低 最大 最終 有り 期日 条機関
染め 概念 概要 構え 止め 歩み 毎年 比較的 渡し 渡り 漏れ 無理
疑問 直接 真剣 社会的 経済的 纏め 老い 育ち 自主的 見込み 詳細 調べ
貸し 近く 違い 配り 重り 釣り 開き 間違い 隠し 飛ばし 駄目
""".split())
RANKING_STOP = RANKING_STOP | AUDITED_RANK_ONLY
assert len(AUDITED_RANK_ONLY) == 179 and len(RANKING_STOP) == 259
# Protection from nested-term suppression for explicitly rescued candidates.
AUDIT_PROTECTED = frozenset("""
おつ たか のり むつ オウム真理 トン数 一体 一体化 両国 予定 人勧 人工
伸び 作り 割給付 効率的 各省 国際的 姿勢 局削減 展望 希望 年末 意思
意識 態度 政治的 最高 根本的 格好 母体行 毎月 流れ 無駄 理念 産投げ
産投げ会計 総合的 見通し 記憶 話し合い 買い 近年 遣り取り そごう なかつ みずほ りそな
三池 与謝野 中馬 伊勢 伊東 佐川 児玉 前原 大平 大橋 安住 富士
小笠原 岡崎 岡田 成田 松代 松尾 池田 籠池 西川 野田 高原 高市
""".split())
assert len(AUDIT_PROTECTED) == 72 and not (AUDIT_PROTECTED & RANKING_STOP)


def content_term(word):
    return word not in HARD_NOISE


def rankable(word):
    return content_term(word) and word not in RANKING_STOP


def boundary_filler(*forms):
    return any(form in BOUNDARY_FILLERS for form in forms)

