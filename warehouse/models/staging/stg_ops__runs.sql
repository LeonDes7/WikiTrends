-- Grain: one row per pipeline run (run_id).
select
    run_id,
    command,
    status,
    exit_code,
    error_class,
    git_sha,
    pipeline_version,
    started_at,
    finished_at,
    duration_s,
    peak_rss_bytes,
    round(peak_rss_bytes / 1048576.0, 1) as peak_rss_mib,
    platform,
    python as python_version,
    counters
from {{ source('ops', 'runs') }}
