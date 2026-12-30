{{ config(enabled=target.type == 'snowflake') }}
{% set codes = ['B01003_001','B19013_001','B17001_001','B17001_002','B15003_001','B15003_022','B15003_023','B15003_024','B15003_025'] %}
with census as (
  select geoid, run_id, source_hash, parse_json(payload) as p from {{ source('raw','census_acs') }}
)
select geoid, run_id, source_hash as acs_hash
{% for code in codes %}
{% for suffix in ['E','M'] %}
  ,case when p:{{ code }}{{ suffix }}::float >= 0 then p:{{ code }}{{ suffix }}::float end as {{ code }}{{ suffix }}
{% endfor %}
{% endfor %}
from census
