-- One row per seeded QID.
select qid, slug, title, category, former_titles, wiki_url
from read_parquet('{{ var("inputs", "") }}/topics.parquet')
