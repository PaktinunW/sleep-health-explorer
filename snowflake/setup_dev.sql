-- Administrator review only. Confirm every name is unused or owned by this project.
-- Stop on the first error. No user assignments or compute activation in this script.
-- Run one statement at a time. Select the indicated role in the editor.

-- STEP 1 | SECURITYADMIN | Check for existing objects. Stop on any exact match.
show roles like 'SLEEP_LOADER';
show roles like 'SLEEP_BUILDER';
show roles like 'SLEEP_READER';
show warehouses like 'SLEEP_DEV_WH';
show databases like 'SLEEP_HEALTH_DEV';

-- STEP 2 | SECURITYADMIN | Create the three unassigned project roles.
create role if not exists sleep_loader;
create role if not exists sleep_builder;
create role if not exists sleep_reader;

-- STEP 3 | SYSADMIN | Fresh creation only. Stop if SLEEP_DEV_WH already exists.
-- Preserve the disabled ADAPTIVE warehouse pending separate replacement approval.
-- Plain CREATE deliberately fails on a name collision. Do not continue to grants.
CREATE WAREHOUSE SLEEP_DEV_WH
  WAREHOUSE_TYPE = STANDARD
  WAREHOUSE_SIZE = 'XSMALL'
  ENABLE_QUERY_ACCELERATION = FALSE
  INITIALLY_SUSPENDED = TRUE
  AUTO_RESUME = FALSE
  AUTO_SUSPEND = 60
  STATEMENT_TIMEOUT_IN_SECONDS = 300;
show warehouses like 'SLEEP_DEV_WH';
-- Stop unless type is STANDARD, size is X-Small, state is SUSPENDED and auto_resume is false.

-- STEP 4 | SYSADMIN | Create the project database, schemas and empty tables.
create database if not exists sleep_health_dev;
create schema if not exists sleep_health_dev.raw;
create schema if not exists sleep_health_dev.staging;
create schema if not exists sleep_health_dev.analytics;
create schema if not exists sleep_health_dev.marts;
create schema if not exists sleep_health_dev.ml;
create schema if not exists sleep_health_dev.audit;
create table if not exists sleep_health_dev.raw.cdc_places (run_id varchar(64), geoid varchar(5), payload varchar, source_hash varchar(64));
create table if not exists sleep_health_dev.raw.census_acs (run_id varchar(64), geoid varchar(5), payload varchar, source_hash varchar(64));
create table if not exists sleep_health_dev.raw.boundaries (run_id varchar(64), vintage integer, source_hash varchar(64));
create table if not exists sleep_health_dev.audit.pipeline_runs (run_id varchar(64), loaded_at timestamp_tz, manifest varchar);
create table if not exists sleep_health_dev.audit.data_quality_results (run_id varchar(64), checked_at timestamp_tz, result varchar);

-- STEP 5 | SECURITYADMIN | Grant only the approved project privileges.
grant usage on warehouse sleep_dev_wh to role sleep_loader;
grant usage on database sleep_health_dev to role sleep_loader;
grant usage on warehouse sleep_dev_wh to role sleep_builder;
grant usage on database sleep_health_dev to role sleep_builder;
grant usage on warehouse sleep_dev_wh to role sleep_reader;
grant usage on database sleep_health_dev to role sleep_reader;
grant usage on schema sleep_health_dev.raw to role sleep_loader;
grant select,insert,delete on table sleep_health_dev.raw.cdc_places to role sleep_loader;
grant select,insert,delete on table sleep_health_dev.raw.census_acs to role sleep_loader;
grant select,insert,delete on table sleep_health_dev.raw.boundaries to role sleep_loader;
grant usage on schema sleep_health_dev.raw to role sleep_builder;
grant select on table sleep_health_dev.raw.cdc_places to role sleep_builder;
grant select on table sleep_health_dev.raw.census_acs to role sleep_builder;
grant usage on schema sleep_health_dev.audit to role sleep_loader;
grant select,insert,delete on table sleep_health_dev.audit.pipeline_runs to role sleep_loader;
grant select,insert,delete on table sleep_health_dev.audit.data_quality_results to role sleep_loader;
grant usage on schema sleep_health_dev.audit to role sleep_builder;
grant select on table sleep_health_dev.audit.pipeline_runs to role sleep_builder;
grant usage,create table,create view on schema sleep_health_dev.staging to role sleep_builder;
grant usage,create table,create view on schema sleep_health_dev.analytics to role sleep_builder;
grant usage,create table,create view on schema sleep_health_dev.marts to role sleep_builder;
grant usage on schema sleep_health_dev.marts to role sleep_reader;
grant select on future tables in schema sleep_health_dev.marts to role sleep_reader;

-- STEP 6 | SECURITYADMIN | Metadata checks only.
show schemas in database sleep_health_dev;
show tables in database sleep_health_dev;
show grants to role sleep_loader;
show grants to role sleep_builder;
show grants to role sleep_reader;
show future grants in schema sleep_health_dev.marts;
show warehouses like 'SLEEP_DEV_WH';
