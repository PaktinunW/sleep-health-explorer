select geo_key, metric_key, segment_key, reference_period
from {{ ref('fact_observation') }}
group by 1, 2, 3, 4
having count(*) > 1
