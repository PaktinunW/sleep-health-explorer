{{ config(schema='MARTS') if config is defined else '' }}
select g.geoid, g.name as county, g.state, g.state_fips, g.boundary_vintage,
       s.sleep_year, 2025 as source_release, 'AgeAdjPrv' as estimate_type, '2018-2022' as acs_period,
       s.acs_matched, s.run_id, s.source_hash, s.acs_hash, s.loaded_at,
       s.short_sleep_pct is null as missing_sleep, s.median_income is null as missing_income,
       max(case when f.metric_key = 'short_sleep_pct' then f.value end) as short_sleep_pct,
       max(case when f.metric_key = 'poverty_pct' then f.value end) as poverty_pct,
       max(case when f.metric_key = 'median_income' then f.value end) as median_income,
       max(case when f.metric_key = 'bachelors_plus_pct' then f.value end) as bachelors_plus_pct,
       max(case when f.metric_key = 'population' then f.value end) as population,
       max(f.lower_ci) as ci_low, max(f.upper_ci) as ci_high, max(f.moe) as median_income_moe
from {{ ref('dim_geography') }} as g
join {{ ref('stg_county_sleep') }} s on s.geoid=g.geoid
left join {{ ref('fact_observation') }} as f on f.geo_key = g.geo_key
group by g.geoid, g.name, g.state, g.state_fips, g.boundary_vintage, s.sleep_year,
         s.acs_matched, s.run_id, s.source_hash, s.acs_hash, s.loaded_at, s.short_sleep_pct, s.median_income
