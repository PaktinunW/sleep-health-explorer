{% if target is defined and target.type == 'snowflake' %}
select c.geoid, c.county, c.state, c.sleep_year, c.short_sleep_pct, c.ci_low, c.ci_high,
       a.B01003_001E as population, a.B19013_001E as median_income, a.B19013_001M as median_income_moe,
       100.0*a.B17001_002E/nullif(a.B17001_001E,0) as poverty_pct,
       100.0*(a.B15003_022E+a.B15003_023E+a.B15003_024E+a.B15003_025E)/nullif(a.B15003_001E,0) as bachelors_plus_pct,
       case when a.geoid is null then 'no' else 'yes' end as acs_matched,
       c.run_id, c.source_hash, a.acs_hash, c.loaded_at
from {{ ref('stg_cdc_sleep') }} c
left join {{ ref('stg_census_acs') }} a on a.geoid=c.geoid and a.run_id=c.run_id
{% else %}
select s.*, 'local' as run_id, 'unknown' as source_hash, 'unknown' as acs_hash, 'unknown' as loaded_at
from {{ source('mart','county_sleep') }} s
{% endif %}
