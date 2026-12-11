select * from {{ ref('fact_observation') }}
where (metric_key like '%_pct' and value not between 0 and 100)
   or value < 0
   or lower_ci > value
   or upper_ci < value
