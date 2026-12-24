-- One row per active QID and calendar day through the last observation.
with claims as (
    select qid, title as primary_title, unnest(list_prepend(title, former_titles)) as title
    from {{ ref('dim_topic') }}
), observed as (
    select qid, date, sum(views)::bigint as views
    from claims join {{ ref('stg_pageviews') }} using (title)
    group by qid, date having bool_or(title = primary_title)
), calendar as (
    select unnest(generate_series(min(date), max(date), interval 1 day))::date as date
    from {{ ref('stg_pageviews') }}
)
select t.qid, c.date, o.views
from {{ ref('dim_topic') }} t join calendar c on c.date >= t.first_date
left join observed o on o.qid = t.qid and o.date = c.date
