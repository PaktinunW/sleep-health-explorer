select geoid, county, state, short_sleep_pct, poverty_pct, median_income,
       bachelors_plus_pct, population, ci_low, ci_high, median_income_moe
from {{ ref('stg_county_sleep') }}
except
select geoid, county, state, short_sleep_pct, poverty_pct, median_income,
       bachelors_plus_pct, population, ci_low, ci_high, median_income_moe
from {{ ref('mart_county_sleep') }}
