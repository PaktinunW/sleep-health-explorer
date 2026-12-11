select 'county-' || s.geoid || '-2022' as geo_key,
       v.metric_key, v.segment_key, v.reference_period,
       v.value, v.lower_ci, v.upper_ci, v.moe
from {{ ref('stg_county_sleep') }} as s
cross join lateral (values
  ('short_sleep_pct', 'all_adults', s.sleep_year::text, s.short_sleep_pct, s.ci_low, s.ci_high, null::numeric),
  ('population', 'total_population', '2018-2022', s.population, null, null, null),
  ('median_income', 'households', '2018-2022', s.median_income, null, null, s.median_income_moe),
  ('poverty_pct', 'poverty_universe', '2018-2022', s.poverty_pct, null, null, null),
  ('bachelors_plus_pct', 'adults_25_plus', '2018-2022', s.bachelors_plus_pct, null, null, null)
) as v (metric_key, segment_key, reference_period, value, lower_ci, upper_ci, moe)
