-- Run from project root with a dedicated database selected and exit-on-error enabled.
create schema if not exists mart;
create schema if not exists sleep_analytics;
create temporary stage sleep_analytics.sleep_upload;
put 'file://&csv_path' @sleep_analytics.sleep_upload;
create table mart.county_sleep (
    geoid varchar(5), county varchar, sleep_year integer,
    short_sleep_pct float, ci_low float, ci_high float,
    population integer, median_income float, median_income_moe float,
    poverty_pct float, bachelors_plus_pct float, acs_matched varchar, state varchar(2)
);
copy into mart.county_sleep from @sleep_analytics.sleep_upload
file_format=(type=csv skip_header=1 field_optionally_enclosed_by='"' empty_field_as_null=true)
on_error=abort_statement;
