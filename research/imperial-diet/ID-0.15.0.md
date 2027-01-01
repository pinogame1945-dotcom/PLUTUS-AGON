# ID-0.15.0 — exact historical terms and full personal names

Parent ID-0.14.0 (run 53133918759); editorial review of the 5,800 distinctive ranking slots across 1890–1947. The new policy is additive to the prior engine and does not touch the source archive, baseline tokenizer, or public Pages deployment.

## Source evidence and scope

The previous review identified 94 slots requiring a fix or further judgment. After examining archived speech samples:
- Grammar/document fragments: ミマス (望ミマス), ンド (殆ンド), 占い (占メテ), くば (若クバ/無クバ), 依リ別冊, もつ (ごもつとも), やく (OCR of マス in 1937). Rank-only exclusion; search remains unchanged.
- Historic compounds: 樟脳 / 樟脳油 / 露探 / 露探事件 / 航海奨励法 / 造船奨励法 / 斎館 / 震火災 / 阪鶴線 etc. Confirmed surface spellings are counted per original cleaned analyzed speech. Different distinct concepts may overlap, but canonical labels are replaced, never added on top of the old token count.
- Persons: exact full-name spellings, including 星亨, 元田肇, 鈴木富士弥, 加藤友三郎, 田中祐四郎 and 富田幸次郎. High-confidence title-qualified 高橋是〓 is counted as 高橋是清 only where the literal prime-minister title is present; bare 高橋是 is never guessed. Bare given-name and ambiguous single-character fragments remain searchable. Proper name surface variants are explicit and do not modify the speaker profile.
- 西伯利 → シベリア; documented チエック軍・チエック、スロバック forms → チェコ only in the listed explicit contexts. Old candidate labels stay searchable. 商品劵, 歸化, 虛偽, 樞要 are canonicalized as 商品券, 帰化, 虚偽, 枢要 via exact-spelling count, not general OCR replacement.
- Hold 桂, 原, 森, 張, 蕃, 買い, 借り. Real single-character surnames and historical usage must not be automatically removed.
- 1937: 現送 is genuine financial vocabulary (正貨現送); retained.

Evidence examples: [1893 星亨](https://teikokugikai-i.ndl.go.jp/txt/000413242X04618930228/1), [1902 樟脳](https://teikokugikai-i.ndl.go.jp/txt/001613242X01219020206/14), [1904 露探](https://teikokugikai-i.ndl.go.jp/txt/002011487X00119040324/12), [1920 チエック軍](https://teikokugikai-i.ndl.go.jp/txt/004213242X00519200124/3), [1928 鈴木富士彌](https://teikokugikai-i.ndl.go.jp/txt/005513242X00519280427/105), [1937 OCR やく](https://teikokugikai-i.ndl.go.jp/txt/007010060X00819370315/15).

## Gate and reproducibility

Natural-language source audit is sample-based. Exact spelling counts, by contrast, are checked per analyzed speech against an independent regex oracle. The annual 20-occurrence retention threshold, original feature formula, old literal-term totals, unchanged baseline tokens and analyzed speech counts, full 58-year manifest digest, and prior protected vocabulary tests must all pass. The five raw-archive gates are 1902, 1904, 1920, 1928, and 1937. 53 remaining years run after gates, max parallel 5. The integrated artifact compares against ID-0.14.0. No new NDL requests and no Pages publication.
