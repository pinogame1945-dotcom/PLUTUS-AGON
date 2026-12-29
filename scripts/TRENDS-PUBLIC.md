# Experimental public JSON layout (schema 1)

One snapshot (here 2025) is an immutable directory. All integer IDs are local to
that directory, not permanent member/word IDs. Do not mix files from different
snapshots; publish complete snapshots atomically. This benchmark does not deploy
anything to GitHub Pages. It exports only aggregate information.

* Start with `index.json`: overview rankings, source coverage, month
  denominators, field layouts, counts and shard sizes.
* Load `words/index.json` only for full term search. The row index is the word
  ID. Fields are named by `word_index_fields` in the manifest. Every retained
  word is indexed (minimum 20 annual occurrences in this experiment).
* Word ID n: fetch `words/{floor(n / word_shard):04d}.json`, select
  `rows[n % word_shard]`; fields follow `word_detail_fields`. Each month count
  follows the manifest month order. Top breakdowns are [entity ID, count].
  Source entries are [local source ID, count], indexing this shard's
  `sources` array with columns `source_fields`. If url_override is null,
  derive https://kokkai.ndl.go.jp/txt/{issueID}/{integer speech order} from
  speechID split at its last underscore; otherwise use url_override verbatim.
* `entities.json` maps entity IDs to labels and baseline token totals, per
  `entity_fields`. Entity IDs are the corresponding row index. Members are
  identified by normalized name/reading and recorded caucus, not a historical
  roster.
* For an entity ID n, fetch `members/{floor(n / profile_shard):04d}.json`
  (or caucuses/committees); select row n % profile_shard. Fields follow
  `profile_fields`; term rows are [word ID, count] and member distinctive
  rows are [word ID, count, relative index].
* Rate = count × 10,000 / relevant baseline token total, rounded to three
  decimal places; null for a zero denominator. Member distinctive comparison
  uses (global count - member count) and (global tokens - member tokens).
* Fetch `trends/YYYY-MM.json` for that month's rising/emerging rankings.
  Prior three calendar months pooled; minimum 30,000 baseline tokens in
  both periods. No infinite growth for small/zero historic counts.
* All retained word counts, distinct mention counts, monthly counts, existing
  limited top-8 breakdowns, top-3 source examples, top-30 entity terms and
  top-20 member distinctive terms are retained. The verbose analysis object is
  measured but not published. No transcript excerpts, full text, or tokens
  per speech appear in the public candidate.

This is a year benchmark; cross-year identity reconciliation, co-occurrence
and incremental backfill are separate work. A later multi-year publisher
should version snapshots and deliver years or time ranges independently.

## Analysis revision 2: normalized compound labels

The public layout remains schema 1; `analysis_revision: 2` distinguishes the
changed vocabulary. Compare years only when analysis revisions match. The
baseline noun-token denominator is unchanged (Sudachi C, as before).
Adjacent noun spans are 2–6 morphemes; 4+ morphemes require a specific
name/law/policy ending or explicit vocabulary. Selected nominal suffixes may
complete names without contributing new baseline tokens. The 20-occurrence
threshold still applies.

Only explicitly reviewed aliases are normalized. Exact same-term overlapping
morpheme spans count once; different concepts can overlap, and disjoint mentions
count separately. Qualified short forms (e.g. foreign academic councils) are
not automatically mapped to the domestic organization. Bare short forms use
the domestic Diet-context interpretation; this remains a heuristic, not
semantic entity disambiguation. Preserve meaningful protected terms.
A fragment can be dropped only with direct containment evidence in a retained
longer term and little independent lexical use. The benchmark summary reports
matched alias spans before deduplication, number of overlapping matches removed,
long-span matches, and selected canonical/fragment counts.

For multi-year comparisons, regenerate each year with the same code and
dictionary version. The exploratory workflow runs its selected years serially
to avoid concurrent API collection; separate versioned artifacts preserve
earlier revisions. No Pages deployment is performed.
