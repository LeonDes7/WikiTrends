-- First observation is always of the primary title.
select t.qid, t.slug, t.title, replace(t.title, '_', ' ') as label,
       t.category, t.former_titles, min(p.date) as first_date, t.wiki_url
from {{ ref('stg_topics') }} t
left join {{ ref('stg_pageviews') }} p using (title)
group by all
