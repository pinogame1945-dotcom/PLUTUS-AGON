"""Rank-only audit from exact extraction. Exact labels, no substring rules."""
import argparse,csv,json,collections,pathlib
parser=argparse.ArgumentParser()
parser.add_argument("--source",type=pathlib.Path,required=True)
parser.add_argument("--output",type=pathlib.Path,required=True)
args=parser.parse_args()
SOURCE=args.source/"rank_rows.csv"
meta=json.loads((args.source/"summary.json").read_text())
old=set(meta['existing_excluded'])
# All decisions apply to whole labels only, not components of compounds.
groups={
 'discussion_formula':'''伺い さっき 今般 云々 所存 目下 御苦労 御手元 御自身 私自身 自身 自ら 先ほど 先程 仰せ 何分 一生懸命 一言 一々 互い 一緒 一遍 何事 御免 ゆえん 所見 了承 了解 納得 勘案 鋭意 如何 御客様 御母様''',
 'function_or_vague_reference':'''始め はじめ そう 向こう 辺り なかつ おつ 幾つ 幾ら 両方 他方 何度 何回 各方面 以来 以内 多少 何人 一部 一回 一度 一時 近く 前後 例え ばか 一同 中身 一面 こちら そちら あちら どちら どこ''',
 'fragment':'''取り 入り 聞き 付け 出し 上げ 引き 積み 減らし 触れ 詰め 改め 止め 合わせ 代わり 調べ 投げ 配り 重り 繋ぎ 纏め 因み 局削減 割給付 産投げ 産投げ会計''',
 'bare_quantity_or_time':'''箇年 箇所 箇国 丁目 号条約 号台風 箇月単位 十七条 十八条 十人 五月 トン数 年内 年末 年次 毎月 毎年 期日 何回 何度''',
}
# Context-dependent cases: keep in current rankings pending source/POS review.
ambig_groups={
 'ambiguous_general':'''動き 流れ 作り 伸び 近年 去年 見込み 見通し 話し合い 違い 間違い 遣り取り 仕方 予定 予想 一体 一体化 姿勢 態度 真剣 最高 最大 最終 最低 直接 参考 具合 希望 展望 記憶 疑問 認識 想像 意思 意識 意向 意図 理念 概念 概要 詳細 総合的 根本的 技術的 政治的 国際的 社会的 経済的 比較的 合理的 実質的 効果的 効率的 自主的 積極的 抜本的 全面的 普通 無理 無駄 駄目 格好 各般 何分 各社 各国 各党 両国 両院 両党 各省''',
 'ambiguous_fragments_or_aliases':'''かり けい せん もん たか はり ます まち もち のり しま さけ つくり むつ ひも いも たこ かさ かぎ 買い 売り 貸し 払い 乗り 休み 伝え 構え 開き 歩み 渡し 渡り 漏れ 寄せ 控え 捌き 染め 隠し 飛ばし 釣り 割れ 替え 有り 定め 学び 育ち 老い 伸び 取り纏め 条機関 三条 四条 五条 八条 オウム真理 人工 人勧 母体行''',
 'name_or_organization_context':'''高市 安倍 岡田 前原 与謝野 籠池 佐川 児玉 小笠原 成田 大平 安住 池田 伊東 岡崎 松尾 松代 西川 野田 三池 中馬 大橋 共栄 富士 高原 与謝野 伊勢 そごう みずほ りそな なかつ''',
}
# Explicit substantive subjects erroneously on old rank-only blacklist.
restore={'環境','情報'}
# Protect ambiguous short forms rather than blindly removing them.
# "御母様" can be real policy testimony; "所見" is relevant to medical/legal contexts;
# "改め" may stand for legal revision; "局削減"/"割給付"/"産投げ" may be meaningful in older usage.
# Keep these unless source evidence confirms noise.
downgrade={'御母様','御客様','所見','何分','一時','近く','前後','一部','なかつ','おつ','調べ','改め','止め','局削減','割給付','産投げ','産投げ会計','年末','年次','毎月','毎年','期日','トン数','代わり','重り','引き','配り','上げ','付け','出し','合わせ','投げ','纏め','ばか','一面'}
newdict={}
for cat,st in groups.items():
 for w in st.split():
  if w not in downgrade:newdict.setdefault(w,cat)
review={}
for cat,st in ambig_groups.items():
 for w in st.split():review.setdefault(w,cat)
for w in downgrade:review.setdefault(w,'source_context_needed')
# Existing stop words remain excluded from default ranks unless verified restore.
# Prior exclusions that may become useful in a separate parliamentary-procedure view.
old_review=set('事情聴取 法改正 法律改正 修正案 法律案 改正案 実態把握 実情調査 前年度比 調査方法 常任委員会 政務次官 協議会 審議会 専門委員会 答申 理事会'.split())
records=collections.defaultdict(lambda:collections.defaultdict(list))
by_year=collections.defaultdict(lambda:collections.defaultdict(dict))
with SOURCE.open(encoding='utf-8-sig',newline='') as f:
 for r in csv.DictReader(f):
  y=int(r['year']);rank=int(r['rank']);w=r['word'];k=r['ranking'];c=int(r['count']);s=float(r['score']);m=int(r['meeting_count'])
  records[w][k].append((y,rank,c,s,m))
  by_year[y][k][w]=(rank,c,s,m)
assert len(by_year)==80
new={w:c for w,c in newdict.items() if w in records and w not in old}
review={w:c for w,c in review.items() if w in records and w not in new and w not in old}
def status(w):
 if w in restore:return 'restore','substantive_policy'
 if w in new:return 'exclude_rank_exact',new[w]
 if w in old:return 'existing_excluded_review' if w in old_review else 'existing_excluded','prior_rank_only'
 if w in review:return 'keep_review',review[w]
 return 'keep_default','not_flagged_by_review_rules'
def inf(a,k):
 arr=a.get(k,[])
 if not arr:return (0,'','')
 v=min(arr,key=lambda v:(v[1],v[0]));return(len(arr),v[1],v[0])
out=args.output;out.mkdir(parents=True,exist_ok=True)
keys=['frequency','distinctive','frequency_unfiltered','distinctive_unfiltered']
with (out/'word_review.csv').open('w',encoding='utf-8-sig',newline='') as f:
 wr=csv.writer(f);wr.writerow(['word','decision','reason']+[f'{k}_{s}' for k in keys for s in ('years_in_top500','best_rank','best_rank_year')])
 for w,a in sorted(records.items()):
  st,why=status(w);wr.writerow([w,st,why]+[v for k in keys for v in inf(a,k)])
stats=collections.Counter(status(w)[0] for w in records)
impact={k:collections.Counter(status(w)[0] for w,a in records.items() for _ in a.get(k,[])) for k in keys}
print('UNIQUE',len(records),'COUNTS',dict(stats),'IMPACT',json.dumps(impact,ensure_ascii=False))
print('NEW',len(new),json.dumps(new,ensure_ascii=False))
print('REVIEW',len(review))
policy={'version':'v6-ranking-audit-proposal-1','source_run':52924030646,'audit_run':52941404732,'matching':'exact normalized whole label only; never substring, never global search removal','new_rank_exclusions':dict(sorted(new.items())),'restore_to_rankings':sorted(restore),'keep_for_source_review':dict(sorted(review.items())),'prior_exclusions_for_later_review':sorted(old_review),'notes':['Search and speaker profiles unaffected. Existing v5 missing terms cannot be restored from this rank audit.','Existing exclusion list otherwise unchanged; only proposed changes, no production change.','Unflagged terms are retained by default, not claimed to be individually verified.','Do not use spelling-only person detection; use actual token POS and context separately.']}
(out/'rank_policy_proposal.json').write_text(json.dumps(policy,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
# Top-30 simulation on merged top500 (filtered/unfiltered), assert secure boundaries.
sim=[]
for y,t in sorted(by_year.items()):
 for k in ['frequency','distinctive']:
  base=t[k];raw=t[k+'_unfiltered'];pool={**raw,**base}
  before=sorted(base.items(),key=lambda a:a[1][0])[:30]
  allowed=[(w,v) for w,v in pool.items() if w not in new and (w not in old or w in restore)]
  after=sorted(allowed,key=lambda a:(-a[1][2],-a[1][1],a[0]))[:30]
  assert len(after)==30
  cutoffs=[min((v[2] for v in t[k0].values())) for k0 in [k,k+'_unfiltered']]
  assert after[-1][1][2]>max(cutoffs),(y,k)
  sim.append({'year':y,'ranking':k,'before':[a[0] for a in before],'after':[a[0] for a in after]})
(out/'top30_comparison.json').write_text(json.dumps(sim,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
summary={'unique_ranked_words':len(records),'unique_by_rank':{k:sum(k in a for a in records.values()) for k in keys},'decisions':dict(stats),'rank_slot_impact':{k:dict(c) for k,c in impact.items()},'proposed_new_exclusions':len(new),'restore':sorted(restore),'source_review':len(review),'top30_simulation_validated':len(sim),'top30_changed':sum(x['before']!=x['after'] for x in sim)}
(out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
for row in sim:
 if row['year'] in [1947,1954,1960,1970,1989,1995,2011,2020,2026] and row['ranking']=='distinctive':
  print(row['year'],'removed',[(w,row['before'].index(w)+1) for w in row['before'] if w not in row['after']], 'added',[w for w in row['after'] if w not in row['before']]); print(' top10',row['after'][:10])
