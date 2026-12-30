select * from {{ ref('stg_county_sleep') }}
where length(geoid) <> 5 or state is null or length(state) <> 2
   or sleep_year is null or sleep_year <> 2022 or population is null
   or acs_matched is null or acs_matched <> 'yes'
   or median_income_moe < 0
   or poverty_pct is null or bachelors_plus_pct is null
   or (short_sleep_pct is not null and (median_income is null or median_income_moe is null))
   or (short_sleep_pct is null and (ci_low is not null or ci_high is not null))
   or (short_sleep_pct is not null and (ci_low is null or ci_high is null or ci_low < 0 or ci_high > 100))
   or (geoid = '48301' and (short_sleep_pct is not null or median_income is not null))
   or (geoid <> '48301' and short_sleep_pct is null)
   or county is null or run_id is null or source_hash is null or acs_hash is null
