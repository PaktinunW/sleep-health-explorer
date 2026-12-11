select g.geoid, g.name as county,
       max(f.value) filter (where f.metric_key = 'short_sleep_pct') as short_sleep_pct,
       max(f.value) filter (where f.metric_key = 'poverty_pct') as poverty_pct,
       max(f.value) filter (where f.metric_key = 'median_income') as median_income,
       max(f.value) filter (where f.metric_key = 'bachelors_plus_pct') as bachelors_plus_pct
from {{ ref('dim_geography') }} as g
left join {{ ref('fact_observation') }} as f on f.geo_key = g.geo_key
group by g.geoid, g.name
