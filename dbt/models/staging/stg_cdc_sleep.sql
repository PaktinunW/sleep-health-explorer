{{ config(enabled=target.type == 'snowflake') }}
with latest as (
  select run_id, loaded_at from {{ source('audit','pipeline_runs') }}
  qualify row_number() over(order by loaded_at desc, run_id) = 1
), places as (
  select c.geoid, c.run_id, c.source_hash, l.loaded_at, parse_json(c.payload) as p
  from {{ source('raw','cdc_places') }} c join latest l on c.run_id=l.run_id
)
select geoid, run_id, loaded_at, source_hash, p:locationname::varchar as county,
       p:stateabbr::varchar as state, p:year::integer as sleep_year,
       nullif(p:data_value::varchar,'')::float as short_sleep_pct,
       nullif(p:low_confidence_limit::varchar,'')::float as ci_low,
       nullif(p:high_confidence_limit::varchar,'')::float as ci_high
from places where p:measureid::varchar='SLEEP' and p:datavaluetypeid::varchar='AgeAdjPrv'
