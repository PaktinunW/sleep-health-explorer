select geo_key, metric_key, segment_key, reference_period, source_release, estimate_type
from {{ ref('fact_observation') }}
group by 1, 2, 3, 4, 5, 6
having count(*) > 1
