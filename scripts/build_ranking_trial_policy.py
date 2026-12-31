"""User-confirmed ranking review trial. No changes to search or tokenization."""
import csv,json,collections,pathlib,argparse
p=argparse.ArgumentParser()
p.add_argument('--audit',type=pathlib.Path,required=True)
p.add_argument('--proposal',type=pathlib.Path,required=True)
p.add_argument('--out',type=pathlib.Path,required=True)
a=p.parse_args()
prior=json.loads((a.audit/'summary.json').read_text())
proposal=json.loads(a.proposal.read_text())
old=set(prior['existing_excluded'])
base=set(proposal['new_rank_exclusions'])
review=set(proposal['keep_for_source_review'])
names={w for w,v in proposal['keep_for_source_review'].items() if v=='name_or_organization_context'}
eligible=review-names
top100=collections.defaultdict(set)
byyear=collections.defaultdict(lambda:collections.defaultdict(list))
for row in csv.DictReader((a.audit/'rank_rows.csv').open(encoding='utf-8-sig')):
 k=row['ranking'];y=int(row['year'])
 if k in ('frequency','distinctive'):
  byyear[y][k].append(row)
  if int(row['rank'])<=100:top100[k].add(row['word'])
rescue=eligible&(top100['frequency']|top100['distinctive'])
extra=eligible-rescue
excluded=old|base|extra
assert len(base)==68 and len(names)==28 and len(rescue)==44 and len(extra)==111
assert len(excluded)==259 and not (excluded&(rescue|names))
policy={'version':'v6-ranking-trial-1','based_on_v5_run':52924030646,'audit_run':52941404732,'matching':'exact normalized whole label only','scope':'default rankings only; keep all v5 retained rows and search, no name handling or tokenizer change','preserve_existing_exclusions':sorted(old),'definite_new_exclusions':sorted(base),'additional_new_exclusions':sorted(extra),'rescued_ambiguous_top100':sorted(rescue),'protected_name_candidates':sorted(names),'excluded_labels':sorted(excluded),'qualification':'An ambiguous candidate is protected if it ranked in top 100 of frequency OR distinctive rankings in any of the 80 years using existing v5 display filter. Previously excluded labels are unchanged.'}
a.out.mkdir(parents=True,exist_ok=True)
(a.out/'ranking_policy_trial.json').write_text(json.dumps(policy,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
changes={};samples={};rows_new=[]
for y,d in sorted(byyear.items()):
 for k,rs in d.items():
  before=rs[:100];after=[r for r in rs if r['word'] not in excluded][:100]
  assert len(after)==100
  # all new exclusions are additive; old source top500 has sufficient eligible terms.
  assert int(after[-1]['rank'])<500
  for new_rank,row in enumerate(after,1):rows_new.append([y,k,new_rank,row['word'],row['count'],row['meeting_count'],row['score'],row['rank']])
  diff=[r for r in before if r['word'] in excluded]
  changes.setdefault(k,collections.Counter()).update({'excluded_top100_slots':len(diff),'changed_top100_years':int(bool(diff)),'excluded_top500_slots':sum(r['word'] in excluded for r in rs),'first_place_changes':int(before[0]['word']!=after[0]['word'])})
  if k=='distinctive' and y in [1947,1954,1960,1970,1984,1989,1995,1996,2011,2019,2020,2026]:
   samples[y]={'before':[r['word'] for r in before[:10]],'after':[r['word'] for r in after[:10]],'removed':[r['word'] for r in diff]}
with (a.out/'top100_trial.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['year','ranking','new_rank','word','count','meeting_count','score','previous_rank']);w.writerows(rows_new)
summary={'all_years':len(byyear),'previous_exclusion_labels':len(old),'new_definite':len(base),'new_additional':len(extra),'new_excluded_labels':len((base|extra)-old),'total_excluded_labels':len(excluded),'rescued':len(rescue),'rescued_distinctive_top100':len(rescue&top100['distinctive']),'protected_name_candidates':len(names),'displayed_top100_rows':len(rows_new),'impact':changes,'samples':samples}
(a.out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False,indent=2))
