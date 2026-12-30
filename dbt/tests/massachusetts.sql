select count(*) from {{ ref('mart_county_sleep') }} where state='MA' having count(*) <> 14
