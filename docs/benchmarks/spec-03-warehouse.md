# Spec 03 synthetic warehouse benchmark

Measured 2026-12-24 on Windows, AMD Ryzen 7 9700X, Python 3.12.14.
From `pipeline/` with the project virtual environment active, run
`python benchmarks/bench_warehouse.py`. No network access is required.

The fixture uses 1,000 synthetic topics with 1,096 consecutive observations each
through 2026-12-23 in this run. The deterministic series uses one category and
short synthetic titles. Real data sizes and timing may differ.

| Measurement | Final run (5aaac8b pipeline) |
|---|---:|
| Silver rows | 1,096,000 |
| Transform, validate and export, seconds | 20.99434019997716 |
| Python process peak working set, bytes | 352,600,064 |
| Sampled process tree maximum RSS, bytes | 363,495,424 |
| index.json, bytes | 485,152 |
| Largest topic JSON, bytes | 17,604 |
| All exported JSON, bytes | 18,026,996 |

The wall timer excludes fixture generation and file size inspection. It includes
dbt run (7 models) and dbt test (19 passed). The Python high-water mark covers
the process lifetime including fixture generation. The separate Windows process
tree measurement sums RSS including dbt children every 50 ms during the timed
commands. It may miss short peaks or count shared pages multiple times.
Sizes are uncompressed. Both per-file limits passed.

An earlier run before the final gate checks took 21.05178529996192 seconds with
387,801,088 bytes Python peak and 445,898,752 bytes sampled process tree peak.
The three JSON byte counts were identical.
