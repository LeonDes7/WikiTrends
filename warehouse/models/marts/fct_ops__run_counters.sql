-- Grain: one row per (run_id, counter). Long format for benchmarking request volume, bytes
-- transferred, files written and snapshot sizes over time.
with runs as (
    select run_id, command, started_at, counters
    from {{ ref('stg_ops__runs') }}
),

entries as (
    select run_id, command, started_at, unnest(map_entries(counters)) as entry
    from runs
)

select
    run_id,
    command,
    started_at,
    entry.key as counter,
    entry.value as value
from entries
