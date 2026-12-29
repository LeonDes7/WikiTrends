# Spec 03 — Data Warehouse and Transformation: Tasks

- [ ] 1. Fixture lake
  - [ ] 1.1 Build a small synthetic fixture lake (labelled synthetic) covering: rename, redirect,
        late title, source disagreement, gap, unicode titles
  - _Requirements: Testing requirements_

- [ ] 2. Staging models
  - [ ] 2.1 `normalize_title` macro + unit tests
  - [ ] 2.2 `stg_pageviews_daily` with precedence and reconciliation output
  - [ ] 2.3 `stg_wiki_top_daily` with non-article flags
  - [ ] 2.4 `stg_pages`, `stg_entities`, `stg_sitelinks`
  - _Requirements: 1.1–1.5, 2.1–2.2, 3.1–3.3_

- [ ] 3. Identity
  - [ ] 3.1 `int_title_resolution`, `int_topic_title_set`, conflict test
  - [ ] 3.2 `dim_topic` with slug generation and `slug_history`; collision unit tests
  - _Requirements: 4.1–4.6_

- [ ] 4. Daily topic fact
  - [ ] 4.1 Universe latest complete date
  - [ ] 4.2 Spine + observation status; unit tests per status
  - [ ] 4.3 `fct_topic_daily`, `fct_wiki_leaderboard`, `agg_category_daily`
  - _Requirements: 5.1–5.3_

- [ ] 5. Categories
  - [ ] 5.1 `category_class_map` seed from `config/categories.yaml`; overrides from topic YAML
  - [ ] 5.2 `bridge_topic_category` with exactly-one-primary test
  - _Requirements: 6.1–6.3_

- [ ] 6. Partitions and transform command
  - [ ] 6.1 Affected-partition detection, partition overwrite, manifest commit
  - [ ] 6.2 `rebuild` command
  - [ ] 6.3 Replay test
  - _Requirements: 7.1–7.4_

- [ ] 7. Data-quality gate
  - [ ] 7.1 dbt tests on every model; freshness, volume, reconciliation checks in Python
  - [ ] 7.2 `validate` command and exit code; seeded-bad fixture test
  - [ ] 7.3 Benchmark transform on the real lake; record in `docs/benchmarks/`
  - _Requirements: 8.1–8.5_

- [ ] 8. Documentation
  - [ ] 8.1 Generate `DATA_DICTIONARY.md` from dbt docs; schema diagram in `docs/diagrams/`
  - [ ] 8.2 Verify Meta Platforms continuity on real data (screenshot/query output in PR)
  - _Requirements: Completion criteria_
