{{ config(schema='MARTS') if config is defined else '' }}
select geoid, county, state, short_sleep_pct, poverty_pct, ci_low, ci_high,
       ci_high-ci_low as ci_width, ci_high-ci_low >= 10 as wide_interval,
       short_sleep_pct is null or poverty_pct is null as missing_input,
       ci_low >= 40 and poverty_pct >= 15 as review_candidate
from {{ ref('mart_county_sleep') }}
