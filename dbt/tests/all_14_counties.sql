-- Historical filename retained for existing dbt selectors.
select count(*) as counties from {{ ref('dim_geography') }}
having count(*) <> 3144 or count(distinct state) <> 51
