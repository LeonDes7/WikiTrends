with periods as (
    select qid, 'week' as grain, date_trunc('week', date)::date as start, views
    from {{ ref('fct_topic_daily') }}
    union all
    select qid, 'month', date_trunc('month', date)::date, views
    from {{ ref('fct_topic_daily') }}
)
select qid, grain, start, sum(views)::bigint as views,
       count(views) = case grain when 'week' then 7 else day(last_day(start)) end as complete
from periods
group by qid, grain, start
