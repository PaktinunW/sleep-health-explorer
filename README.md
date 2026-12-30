# Sleep Health Explorer · US counties

Compare modeled short sleep, income, poverty and education across counties. A hypothetical community planning team can compare Massachusetts with the national distribution, inspect uncertainty and estimate outreach event capacity.

[Runbook and lineage](docs/RUNBOOK.md) · [Methods and model card](docs/METHODS.md) · [Implementation status](docs/IMPLEMENTATION_STATUS.md) · [Existing Render demo](https://sleep-health-explorer.onrender.com) (earlier version)

```mermaid
flowchart LR
  CDC[CDC PLACES 2025] --> Python
  ACS[ACS 2018-2022] --> Python
  ZIP[2022 boundaries] --> Python
  Python --> Snapshots --> RAW[Snowflake RAW and AUDIT]
  RAW --> Staging[dbt staging] --> Facts[Dimensions and facts] --> Marts
  Marts -->|Optional development reader| Dash
  CSV[Reviewed local CSV] --> Analysis --> Report[Evaluation JSON] --> Dash
  CSV --> Dash
  ZIP --> Dash
```

The local path and full CDC, ACS and boundary refresh are verified. Snowflake execution awaits authorized development access. No patient data or clinical decisions.

## Quick start

From the repository root in Windows CMD with Python 3.10 installed, reuse .venv if available or create it with `py -3.10 -m venv .venv`.

```bat
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pip check
.venv\Scripts\python pipeline.py local
.venv\Scripts\python -m unittest -v
.venv\Scripts\python app.py
```

On POSIX use `python3.10 -m venv .venv` and replace the interpreter prefix with `.venv/bin/python`. For dashboard use alone, install requirements.txt and run app.py with the existing evaluation.json.

Open http://127.0.0.1:8050. Select **All US counties** or clear Massachusetts. The overview compares unweighted county means. Geography displays a fixed-scale map, 95% limits on hover, the top 25 and full-scope CSV export including missing data. Social determinants compares three indicators with complete-pair correlations and small-group intervals. Predictive analytics stays national. Business recommendations lets you compare screening thresholds and event budgets.

![National map generated from the local snapshot](docs/national.png)

## Findings

The 2022 snapshot has 3,144 county records, all matched to ACS. Loving County, TX lacks a sleep estimate and median income. Across 3,143 complete counties, Pearson correlations with short sleep were +0.57 for poverty, -0.48 for household income and -0.49 for bachelor's attainment or higher. The dashboard uses pairwise complete observations for each scatter plot.

Ridge regression uses those three continuous predictors with fixed alpha 1 to limit instability from correlated inputs. Each of 51 folds holds out a whole state or DC. Scaling and the baseline mean use training rows only. Pooled county mean absolute error was **2.59 percentage points** versus **3.38** for the training mean. This measures geographic generalization within one vintage. Nearby counties may still be correlated. No forecasts, individual risk scores or target imputations are produced.

CDC PLACES 2025 release estimates for 2022 partly incorporate ACS inputs, so shared inputs can inflate associations. Census ACS five-year estimates span 2018–2022. County boundaries use 2022 geography. Associations cannot establish causation or individual outcomes. Short sleep alone does not diagnose insomnia.

## Using the review list

A county planning team can choose a state and an exploratory threshold, compare the point-estimate count with the more conservative lower-limit count, and export the latter for local review. At the example 40% threshold across the US, 857 of 3,143 estimates reach 40% and 26 have a reported lower confidence limit of at least 40%. In Massachusetts both counts are zero. Empty results still export column headers. The original CSV button always exports the full state selection.

The threshold is adjustable and has no clinical meaning. The lower-limit rule favors precise estimates and can underrepresent small counties. Inspect the full export and uncertainty intervals alongside the shortlist. Avoid translating age-adjusted percentages into headcounts. A pilot could track analyst time per review and the share of shortlisted counties with corroborating local data. The project has not measured those outcomes.

## Reproducibility

Run `python pipeline.py public` to compare live CDC and Census geography against the demo. A private CENSUS_API_KEY is required for `python pipeline.py acquire`. See the [runbook](docs/RUNBOOK.md) for individual stages, Snowflake access boundaries, dbt, browser tests and Render preview instructions. Local CI checks are defined in [.github/workflows/offline.yml](.github/workflows/offline.yml). No remote credentials are needed for the offline suite.

[PROJECT_PLAN.md](PROJECT_PLAN.md) contains historical checks. [Version 2 scope](docs/PROJECT_PLAN_V2.md) records the broader upgrade. The current evidence supersedes earlier setup and testing notes.
