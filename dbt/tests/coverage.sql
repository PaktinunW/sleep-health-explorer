select count(*) as counties from {{ ref('mart_county_sleep') }}
having count(*) <> 3144 or count(short_sleep_pct) <> 3143
    or (select count(*) from {{ ref('fact_observation') }}) <> 15720
