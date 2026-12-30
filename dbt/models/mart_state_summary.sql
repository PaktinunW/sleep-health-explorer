{{ config(schema='MARTS') if config is defined else '' }}
select state, count(*) as counties, count(short_sleep_pct) as estimates,
       avg(short_sleep_pct) as unweighted_county_mean,
       percentile_cont(0.5) within group (order by short_sleep_pct) as county_median,
       min(short_sleep_pct) as lowest, max(short_sleep_pct) as highest
from {{ ref('mart_county_sleep') }} group by state
