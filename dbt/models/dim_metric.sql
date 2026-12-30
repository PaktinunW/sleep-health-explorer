select metric_key, metric_name, unit, estimate_type, source,
       case metric_key
         when 'short_sleep_pct' then 'Adults 18+'
         when 'population' then 'All ages'
         when 'median_income' then 'Households'
         when 'poverty_pct' then 'People with poverty status determined'
         when 'bachelors_plus_pct' then 'Adults 25+'
       end as denominator
from (values
  ('short_sleep_pct', 'Sleep under 7 hours', 'percent', 'age-adjusted model estimate', 'CDC PLACES 2025'),
  ('population', 'Total population', 'people', 'survey estimate', 'Census ACS 5-year'),
  ('median_income', 'Median household income', 'USD', 'survey estimate', 'Census ACS 5-year'),
  ('poverty_pct', 'Below poverty line', 'percent', 'survey estimate', 'Census ACS 5-year'),
  ('bachelors_plus_pct', 'Bachelor degree or higher', 'percent', 'survey estimate', 'Census ACS 5-year')
) as t (metric_key, metric_name, unit, estimate_type, source)
