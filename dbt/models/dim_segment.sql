select * from (values
  ('all_adults', 'Adults 18+'),
  ('total_population', 'Total population'),
  ('households', 'Households'),
  ('poverty_universe', 'People with poverty status determined'),
  ('adults_25_plus', 'Adults 25+')
) as t (segment_key, segment_name)
