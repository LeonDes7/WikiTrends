# Spec 02 offline verification

Implementation commit `788e898` passed [all seven CI jobs](https://github.com/LeonDes7/WikiTrends/actions/runs/51678279214). Each Python matrix job ran 223 tests. The separate dbt job ran two. The dry run repeats a synthetic integration scenario.

Local Linux, Python 3.12.16, 225 passed and one live test deselected. Coverage includes the full package. Combined coverage counts executed statements and branch destinations. A dash means the module has no measured branches.

| Module | Statements | Branches | Combined |
|---|---:|---:|---:|
| `__init__.py` | 1/1 | — | 100.0% |
| `bronze/index.py` | 53/53 | 16/16 | 100.0% |
| `bronze/writer.py` | 100/101 | 27/28 | 98.4% |
| `cli.py` | 184/195 | 13/16 | 93.4% |
| `config.py` | 173/175 | 36/38 | 98.1% |
| `errors.py` | 27/27 | — | 100.0% |
| `http/__init__.py` | 2/2 | — | 100.0% |
| `http/attempt.py` | 25/25 | — | 100.0% |
| `http/cache.py` | 37/37 | 4/4 | 100.0% |
| `http/client.py` | 230/234 | 50/54 | 97.2% |
| `http/limiter.py` | 39/39 | 8/8 | 100.0% |
| `http/retry.py` | 44/45 | 13/14 | 96.6% |
| `ingest/backfill.py` | 86/88 | 23/24 | 97.3% |
| `ingest/commands.py` | 95/96 | 35/36 | 98.5% |
| `ingest/compact.py` | 74/74 | 27/28 | 99.0% |
| `ingest/daily.py` | 99/100 | 34/36 | 97.8% |
| `ingest/decision.py` | 38/38 | 6/6 | 100.0% |
| `ingest/plan.py` | 35/35 | 12/12 | 100.0% |
| `ingest/seeding.py` | 89/89 | 32/34 | 98.4% |
| `ingest/study.py` | 169/179 | 62/66 | 94.3% |
| `ingest/validate.py` | 54/54 | 16/16 | 100.0% |
| `lake/__init__.py` | 3/3 | — | 100.0% |
| `lake/keys.py` | 21/21 | 12/12 | 100.0% |
| `lake/local.py` | 81/82 | 13/14 | 97.9% |
| `lake/table.py` | 20/20 | 4/4 | 100.0% |
| `logs.py` | 73/75 | 23/26 | 95.0% |
| `ops/dq_results.py` | 24/24 | 2/2 | 100.0% |
| `ops/gap_ledger.py` | 73/73 | 15/16 | 98.9% |
| `ops/metrics.py` | 76/79 | 8/10 | 94.4% |
| `ops/request_log.py` | 10/10 | 2/2 | 100.0% |
| `runctx.py` | 26/29 | 3/4 | 87.9% |
| `snapshots/__init__.py` | 14/14 | 2/2 | 100.0% |
| `snapshots/backend.py` | 12/12 | — | 100.0% |
| `snapshots/github_backend.py` | 142/159 | 33/46 | 85.4% |
| `snapshots/local_backend.py` | 76/86 | 13/22 | 82.4% |
| `snapshots/models.py` | 113/120 | 6/10 | 91.5% |
| `snapshots/retention.py` | 77/77 | 34/34 | 100.0% |
| `snapshots/store.py` | 250/259 | 89/98 | 95.0% |
| `sources/aggregate_api.py` | 11/11 | — | 100.0% |
| `sources/contracts.py` | 163/163 | 20/20 | 100.0% |
| `sources/dumps.py` | 142/144 | 38/40 | 97.8% |
| `sources/mediawiki.py` | 54/54 | 12/12 | 100.0% |
| `sources/pageviews_api.py` | 55/55 | 12/12 | 100.0% |
| `sources/titles.py` | 16/16 | 4/4 | 100.0% |
| `sources/top_api.py` | 14/14 | 2/2 | 100.0% |
| `sources/wikidata.py` | 29/29 | 8/8 | 100.0% |
| `Total` | 3229/3316 | 769/836 | 96.3% |

## CI history

- [Baseline](https://github.com/LeonDes7/WikiTrends/actions/runs/51670574885)
- [Review fixes](https://github.com/LeonDes7/WikiTrends/actions/runs/51672339678)
- [Dump extraction](https://github.com/LeonDes7/WikiTrends/actions/runs/51673124537)
- [Validation](https://github.com/LeonDes7/WikiTrends/actions/runs/51673674139)
- [Topic seeding](https://github.com/LeonDes7/WikiTrends/actions/runs/51674319107)
- [Backfill and daily ingestion](https://github.com/LeonDes7/WikiTrends/actions/runs/51675893955)
- [Workflows](https://github.com/LeonDes7/WikiTrends/actions/runs/51676549780)
- [Study tooling](https://github.com/LeonDes7/WikiTrends/actions/runs/51677501213)
- [Retention and documentation](https://github.com/LeonDes7/WikiTrends/actions/runs/51678279214)

No Wikimedia traffic, real dump benchmark or reconciliation study was part of verification. Production data quality, transfer speed, memory use on real dumps and successful scheduled operation remain unverified.
