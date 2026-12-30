select count(*) from {{ ref('mart_state_summary') }}
having count(*) <> 51 or sum(counties) <> 3144 or sum(estimates) <> 3143
or (select count(distinct geoid) from {{ ref('mart_outreach_priority') }}) <> 3144
