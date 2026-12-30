{% set metrics = [
    ('short_sleep_pct', 'all_adults'),
    ('population', 'total_population'),
    ('median_income', 'households'),
    ('poverty_pct', 'poverty_universe'),
    ('bachelors_plus_pct', 'adults_25_plus')
] %}
{% for metric, segment in metrics %}
select 'county-' || geoid || '-2022' as geo_key,
       '{{ metric }}' as metric_key, '{{ segment }}' as segment_key,
       {% if metric == 'short_sleep_pct' %}cast(sleep_year as varchar){% else %}'2018-2022'{% endif %} as reference_period,
       run_id, {% if metric == 'short_sleep_pct' %}source_hash, '2025' as source_release, 'AgeAdjPrv'{% else %}acs_hash as source_hash, '2022' as source_release, 'ACS5'{% endif %} as estimate_type,
       cast({{ metric }} as double precision) as value,
       {% if metric == 'short_sleep_pct' %}ci_low{% else %}cast(null as double precision){% endif %} as lower_ci,
       {% if metric == 'short_sleep_pct' %}ci_high{% else %}cast(null as double precision){% endif %} as upper_ci,
       {% if metric == 'median_income' %}median_income_moe{% else %}cast(null as double precision){% endif %} as moe
from {{ ref('stg_county_sleep') }}
{% if not loop.last %}union all{% endif %}
{% endfor %}
