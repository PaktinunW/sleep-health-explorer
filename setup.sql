CREATE SCHEMA IF NOT EXISTS mart;
CREATE TABLE IF NOT EXISTS mart.county_sleep (
    geoid text PRIMARY KEY, county text NOT NULL, sleep_year integer,
    short_sleep_pct numeric, ci_low numeric, ci_high numeric,
    population numeric, median_income numeric, median_income_moe numeric,
    poverty_pct numeric, bachelors_plus_pct numeric, acs_matched text
);
ALTER TABLE mart.county_sleep ADD COLUMN IF NOT EXISTS state text;
