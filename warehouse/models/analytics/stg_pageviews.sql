-- One observed value per title and date.
select title, date, views, requested_at, run_id
from read_parquet('{{ var("inputs", "") }}/raw.parquet')
qualify row_number() over (
    partition by title, date order by requested_at desc, run_id desc, views desc
) = 1
