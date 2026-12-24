with history as (
    select qid, date, views, max(date) over () - date as age
    from {{ ref('fct_topic_daily') }}
), totals as (
    select qid,
        max(views) filter (age = 0) as latest_views,
        max(views) filter (age = 1) as yesterday,
        case when count(views) filter (age between 0 and 6) = 7
             then sum(views) filter (age between 0 and 6) end::bigint as curr_7d,
        case when count(views) filter (age between 7 and 13) = 7
             then sum(views) filter (age between 7 and 13) end::bigint as prev_7d,
        case when count(views) filter (age between 0 and 29) = 30
             then sum(views) filter (age between 0 and 29) end::bigint as curr_30d,
        case when count(views) filter (age between 30 and 59) = 30
             then sum(views) filter (age between 30 and 59) end::bigint as prev_30d,
        case when count(views) filter (age between 364 and 393) = 30
             then sum(views) filter (age between 364 and 393) end::bigint as yoy_30d,
        max(views) as peak_views, arg_max(date, views order by date) as peak_date,
        avg(views) as avg_daily
    from history group by qid
)
select t.qid, latest_views, curr_7d, prev_7d, curr_30d, prev_30d, yoy_30d,
    case when yesterday >= 100 then latest_views / yesterday - 1 end as pct_1d,
    case when prev_7d >= 700 then curr_7d / prev_7d - 1 end as pct_7d,
    case when prev_30d >= 3000 then curr_30d / prev_30d - 1 end as pct_30d,
    case when yoy_30d >= 3000 then curr_30d / yoy_30d - 1 end as pct_yoy,
    curr_7d - prev_7d as delta_7d, peak_views, peak_date, avg_daily,
    case when latest_views is not null then row_number() over (
        order by latest_views desc nulls last, t.qid) end as rank_all,
    case when latest_views is not null then row_number() over (
        partition by category order by latest_views desc nulls last, t.qid) end as rank_category,
    case when delta_7d is not null then row_number() over (
        order by delta_7d desc nulls last, t.qid) end as trending,
    case when pct_7d is not null then row_number() over (
        order by pct_7d desc nulls last, t.qid) end as gainers,
    case when pct_7d is not null then row_number() over (
        order by pct_7d asc nulls last, t.qid) end as losers
from {{ ref('dim_topic') }} t left join totals using (qid)
