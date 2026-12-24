-- Keep gaps within the complete horizon, discard later partial days.
with eligible as (
    select date from {{ ref('int_topic_spine') }}
    group by date having count(views) >= 0.95 * count(*)
)
select qid, date, views from {{ ref('int_topic_spine') }}
where date <= (select max(date) from eligible)
