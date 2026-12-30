select 'county-' || geoid || '-2022' as geo_key,
       'county' as geo_type, geoid, state, county as name,
       left(geoid, 2) as state_fips, 2022 as boundary_vintage
from {{ ref('stg_county_sleep') }}
