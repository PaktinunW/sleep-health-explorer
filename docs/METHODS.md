# Data dictionary and model card

## Frozen county universe

One record per five-character GEOID (two-digit state FIPS and three-digit county code). County equivalents include DC and Connecticut planning regions. The [CDC catalog](https://data.cdc.gov/api/views/swc5-untb) identifies the 2025 PLACES release. The demo pairs its 2022 SLEEP measure with [2018–2022 ACS five-year estimates](https://api.census.gov/data/2022/acs/acs5.html) and [2022 Census geometry](https://www2.census.gov/geo/tiger/GENZ2022/shp/cb_2022_us_county_20m.zip). The original local CSV lacks raw lineage. Version labels follow the supplied release contract. Raw extraction time and original input hashes are unknown. The app hashes the CSV with CRLF normalized to LF and checks the ZIP byte hash separately.

| Fields | Units and universe |
|---|---|
| geoid, county, state, state_fips | String key, CDC county label, postal code, derived state prefix. Import GEOID as text in spreadsheets. |
| sleep_year, source_release, estimate_type | 2022, 2025, AgeAdjPrv. Modeled adult prevalence of sleep below seven hours per 24 hours, age adjusted. |
| short_sleep_pct, ci_low, ci_high | Percent and CDC 95% confidence limits. Blank means unavailable. Wide flag starts at 10 percentage points, an illustrative threshold. |
| population | ACS B01003_001E, all ages. Never multiply by the adult age-adjusted rate. |
| median_income, median_income_moe | B19013_001E and M in 2022 dollars per household, ACS 90% margin of error. |
| poverty_pct | 100 × B17001_002E / B17001_001E, people with poverty status determined. |
| bachelors_plus_pct | 100 × sum of B15003_022E through 025E / B15003_001E, adults 25+. |
| acs_matched, acs_period, boundary_vintage | Row match independent of value availability, five-year window and map year. |
| run_id, source_hash, acs_hash, loaded_at | Warehouse only. Combined content identifier, CDC and ACS SHA-256 and load timestamp. |

Raw ACS keeps E/M pairs including suppressed codes. Negative sentinels become null in staging. Missing components or zero denominators cannot yield percentages. No derived MOE. The reviewed release requires 3,144 unique mapped rows with ACS matches, 51 jurisdictions, 14 Massachusetts rows and exactly one missing sleep and income record, Loving County TX (48301). Review any drift before changing the gates. Puerto Rico ACS rows can remain in RAW outside the CDC join. The local report contains one exclusion and no incomplete labeled cases.

## Descriptive results

Every county has equal weight. Pairwise complete Pearson / Spearman correlations use 3,143 US pairs (one excluded) and 14 MA pairs (none excluded) for each feature. Results match the historical Pearson values to two decimals.

| Scope | Mean | Median | Q1–Q3 | Poverty | Income | Bachelor's+ |
|---|---:|---:|---:|---:|---:|---:|
| US | 37.31% | 37.60% | 34.30–40.20 | .570 / .586 | −.480 / −.521 | −.493 / −.515 |
| MA | 34.78% | 34.50% | 33.63–35.83 | .576 / .463 | −.686 / −.563 | −.801 / −.838 |

The 1.5 IQR rule flags six US observations and one in MA. All remain included. Hampden 39.5% (35.1–43.9) and Middlesex 31.3% (28.0–34.5) differ by 8.2 points. This descriptive comparison does not establish significance. MA is exploratory.

OLS on the 3,143 complete counties explains 40.3% of observed variation in sample. Slopes give percentage points per predictor population SD, conditional on the other predictors. Sandwich standard errors aggregate score vectors by state/DC and apply the CR1 finite-sample correction. They cannot remove cross-border dependence or propagate all source uncertainty.

| Variable | Slope | Cluster SE | VIF |
|---|---:|---:|---:|
| Poverty | 2.122 | .316 | 2.17 |
| Income | .694 | .284 | 3.52 |
| Bachelor's+ | −1.538 | .171 | 2.08 |

The income association reverses after adjustment. Income also has the largest variance inflation factor. Shared variation makes isolated interpretations unreliable. [PLACES methodology](https://www.cdc.gov/places/methodology/index.html) uses ACS information, so the target and predictors may share inputs. These ecological associations cannot identify causes, individual risk, insomnia, intervention effects or cancer outcomes.

## Geographic validation

The prespecified Ridge model extends the original benchmark. Features in order are poverty, median income and bachelor's attainment. No target imputation, geography features, CI inputs, ranking, tuning or clipping. Each of 51 folds holds out all counties in one state or DC. A pipeline fits the scaler and estimator on the other jurisdictions. Forest uses 50 trees, minimum leaf 8 and seed 42. Errors pool all held-out counties.

| Model | MAE (pp) | RMSE (pp) | R² |
|---|---:|---:|---:|
| Training mean | 3.379 | 4.124 | −.033 |
| Linear | 2.593 | 3.211 | .373 |
| Ridge α=1 | 2.593 | 3.211 | .373 |
| Forest | 2.570 | 3.179 | .386 |

Ridge improved MAE by 0.786 points (23.25%). Keep Ridge for readable coefficients. The forest's slightly lower observed error needs independent validation before model selection. All four had zero predictions outside 0–100. Residual means CDC minus Ridge. Hawaii averaged +7.73 points across five counties and South Dakota −5.88 across 66. Geographic transfer varies sharply. Unlabeled cases cannot be scored. Close neighbors can cross holdout boundaries. This is a single-year surrogate for a modeled aggregate, with no clinical or forecasting use.

[Evaluation JSON](../evaluation.json) contains software versions, time, hash, fold assignments by state, observed and held-out values, per-state errors, and refit Ridge parameters. For the descriptive full fit, subtract model.mean from inputs in features order, divide by model.scale, multiply by model.weights and sum with model.intercept. Held-out scores never use that refit. The dashboard hides the local report on a hash mismatch or remote source.

## Interview example

A planning team wants a manageable list for community review. I joined estimates to social indicators by vintage, checked missing counties and compared point and lower-limit screens. At a 40% threshold with no poverty restriction, 857 point estimates qualify nationally and 26 lower limits qualify. Both counts are zero in MA. Raising the poverty floor changes the eligible denominator. A lower-limit rule can overlook places with imprecise estimates. Review excluded areas and ask local partners about access barriers.

The hypothetical calculator floors budget divided by positive event cost, multiplies whole events by attendance and cost, then subtracts spending from budget. Inputs accept up to two decimals. At $50,000, $5,000 and 150 visits, ten events yield 1,500 expected visits with zero balance. Visits can repeat. Track attendance and staff review time in a future pilot. No measured savings, health benefit, real allocation or institutional affiliation is claimed.
