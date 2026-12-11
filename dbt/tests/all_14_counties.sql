select count(*) as counties from {{ ref('dim_geography') }}
having count(*) <> 14
