import csv
import io
import statistics
from functools import lru_cache

import plotly.graph_objects as go
from dash import Dash, Input, Output, State, ctx, dcc, html, no_update

import repository
from analysis import summary
from planning import components, scenario
from sources import NAMES

try:
    rows, shapes, source_label = repository.load()
except Exception:
    rows, shapes, source_label = (
        [],
        {},
        "Selected data source unavailable. Check configuration and snapshot integrity.",
    )
report = repository.report() if rows else None
have = [r for r in rows if r["short_sleep_pct"]]
STATES = sorted({r["state"] for r in rows})
for row in rows:
    row["interval_width_flag"] = components(row)
METRICS = {
    "poverty_pct": "Poverty (%)",
    "median_income": "Median household income ($)",
    "bachelors_plus_pct": "Bachelor's degree or higher (%)",
}
COLS = ["county", "state", "short_sleep_pct", "ci_low", "ci_high", *METRICS]

app = Dash(__name__)
app.title = "Sleep Health Explorer"
server = app.server


@server.get("/health")
def health():
    return ("ready", 200) if rows else ("source unavailable", 503)


def grid(labels, records):
    return html.Table(
        [
            html.Thead(html.Tr([html.Th(label) for label in labels])),
            html.Tbody([html.Tr([html.Td(value) for value in row]) for row in records]),
        ]
    )


def model_panel():
    if not report:
        return html.P("No matching model report available for this source.")
    pred = report["predictions"]
    chart = go.Figure(
        go.Scatter(
            x=[p["actual"] for p in pred],
            y=[p["ridge"] for p in pred],
            text=[p["geoid"] for p in pred],
            mode="markers",
            opacity=0.4,
        )
    )
    chart.add_shape(type="line", x0=25, x1=50, y0=25, y1=50)
    chart.update_layout(xaxis_title="CDC estimate (%)", yaxis_title="Held-out Ridge (%)")
    return html.Div(
        [
            html.P(summary()),
            html.Small(
                f"{report['utc']} | sklearn {report['sklearn']} | seed {report['seed']} | "
                f"{report['excluded']} excluded"
            ),
            grid(
                ["National model", "MAE (pp)", "RMSE (pp)", "R²"],
                [
                    [key, *[f"{m[k]:.3f}" for k in ("mae", "rmse", "r2")]]
                    for key, m in report["metrics"].items()
                ],
            ),
            dcc.Graph(responsive=True, figure=chart, id="predictions"),
            html.P(
                "Refitted Ridge slopes in percentage points per standard deviation, holding other inputs fixed."
            ),
            grid(
                ["Feature", "Slope"],
                [
                    [METRICS[k], f"{v:+.2f}"]
                    for k, v in zip(report["features"], report["model"]["weights"])
                ],
            ),
            html.P(
                "Correlated inputs share information. Nearby states can be similar. This approximates one vintage of modeled county estimates. No forecasts or individual predictions."
            ),
        ]
    )


def regression_panel():
    if not report:
        return "National regression unavailable for this source."
    fit = report["regression"]
    return html.Div(
        [
            html.H3("National regression · all three inputs together"),
            html.P(
                f"R² {fit['r2']:.2f}. Slopes show percentage points per standard deviation. "
                "Standard errors cluster counties by state. Income changes sign after adjustment, so interpret it alongside correlated predictors."
            ),
            grid(
                ["Predictor", "Slope", "Cluster SE", "VIF"],
                [
                    [METRICS[k], *[f"{fit[m][k]:.2f}" for m in ("slopes", "se", "vif")]]
                    for k in METRICS
                ],
            ),
        ]
    )


pages = [
    "Executive overview",
    "Geographic analysis",
    "Social determinants of health",
    "Predictive analytics",
    "Business recommendations",
]


def layout():
    if not rows:
        return html.Main([html.H1("Sleep Health Explorer"), html.P(source_label, role="alert")])
    national = statistics.mean(float(r["short_sleep_pct"]) for r in have)
    return html.Main(
        [
            html.Header(
                [
                    html.Small("PUBLIC HEALTH   /   COUNTY DATA"),
                    html.H1("Sleep Health Explorer"),
                    html.Div(
                        "Adults sleeping less than 7 hours per 24 hours · age-adjusted CDC model estimates for 2022"
                    ),
                    html.Small(source_label + " | PLACES 2025 · ACS 2018–2022 · 2022 boundaries"),
                ]
            ),
            html.Div(
                [
                    html.Label("State · clear for all US counties", htmlFor="state"),
                    dcc.Dropdown(
                        id="state",
                        options=[dict(label=NAMES[s], value=s) for s in STATES],
                        value="MA",
                    ),
                    html.Button("All US counties", id="national"),
                ],
                className="tools",
            ),
            html.Div(id="stats", role="status"),
            dcc.Tabs(
                id="tabs",
                value="0",
                children=[dcc.Tab(label=name, value=str(i)) for i, name in enumerate(pages)],
            ),
            html.Section(
                [
                    html.H2("How does this area compare?"),
                    html.P(id="comparison"),
                    dcc.Graph(responsive=True, style={"height": "320px"}, id="distribution"),
                    html.P(
                        f"US benchmark · {national:.2f}% unweighted county mean. "
                        "Each county counts equally regardless of population. This is not a resident prevalence."
                    ),
                    html.P(
                        f"National coverage · {len(rows):,} ACS matches and mapped counties. "
                        f"{len(rows) - len(have)} missing sleep estimate. Export includes missing data."
                    ),
                ],
                id="page0",
            ),
            html.Section(
                [
                    html.H2("Geographic analysis"),
                    dcc.Loading(dcc.Graph(responsive=True, style={"height": "520px"}, id="map")),
                    html.P(
                        "Fixed color range 25–50% with end colors beyond the limits. Gray indicates missing data. Hover for 95% confidence limits."
                    ),
                    html.Button("Export CSV", id="export"),
                    dcc.Download(id="download"),
                    html.H3("Highest short sleep estimates · up to 25 counties"),
                    html.Div(id="table"),
                ],
                id="page1",
                hidden=True,
            ),
            html.Section(
                [
                    html.H2("Social determinants of health"),
                    html.Label("Compare with", htmlFor="metric"),
                    dcc.Dropdown(
                        id="metric",
                        options=[{"label": v, "value": k} for k, v in METRICS.items()],
                        value="poverty_pct",
                        clearable=False,
                    ),
                    dcc.Graph(responsive=True, id="scatter"),
                    html.P(
                        "Line shows the fitted linear association. Pearson r uses complete pairs. "
                        "Vertical bars show 95% intervals for small groups. Small samples are exploratory."
                    ),
                    regression_panel(),
                ],
                id="page2",
                hidden=True,
            ),
            html.Section(
                [html.H2("Predictive analytics · national"), model_panel()], id="page3", hidden=True
            ),
            html.Section(
                [
                    html.H2("Counties for further review"),
                    html.P(
                        "Illustrative minimum short sleep (%) and poverty (%). Compare point estimates with the more conservative lower 95% limit. "
                        "This can underrepresent small counties. Check local evidence and consult community partners before action."
                    ),
                    dcc.Slider(
                        id="threshold",
                        min=0,
                        max=60,
                        step=1,
                        value=40,
                        marks={v: f"{v}%" for v in range(0, 61, 10)},
                    ),
                    html.Label("Minimum poverty (%)", htmlFor="poverty"),
                    dcc.Slider(
                        id="poverty",
                        min=0,
                        max=50,
                        step=1,
                        value=0,
                        marks={v: f"{v}%" for v in range(0, 51, 10)},
                    ),
                    html.P(id="review-count", role="status"),
                    html.Div(id="shortlist"),
                    html.Button("Export review list", id="review-export"),
                    dcc.Download(id="review-download"),
                    html.H2("Hypothetical event budget"),
                    *[
                        html.Label(
                            [
                                label,
                                html.Br(),
                                dcc.Input(
                                    id=k,
                                    type="number",
                                    min=0,
                                    step=0.01,
                                    value=v,
                                    style={"width": "215px"},
                                ),
                            ]
                        )
                        for label, k, v in [
                            ("Budget ($)", "budget", 50000),
                            ("Cost per event ($)", "cost", 5000),
                            ("Visits per event", "attendance", 150),
                        ]
                    ],
                    html.P(id="scenario", role="status"),
                    html.P(
                        "Visits may repeat. Validate costs and attendance locally. No funding decisions or health outcomes are implied."
                    ),
                ],
                id="page4",
                hidden=True,
            ),
            html.Footer(
                [
                    html.A("CDC PLACES", href="https://data.cdc.gov/api/views/swc5-untb"),
                    " · ",
                    html.A("ACS", href="https://api.census.gov/data/2022/acs/acs5.html"),
                    html.P(
                        "PLACES uses ACS inputs. County associations cannot establish causation or individual risk. Short sleep is not an insomnia diagnosis."
                    ),
                ]
            ),
        ]
    )


app.layout = layout()


@app.callback(Output("state", "value"), Input("national", "n_clicks"), prevent_initial_call=True)
def reset_scope(clicks):
    return None


@app.callback([Output(f"page{i}", "hidden") for i in range(5)], Input("tabs", "value"))
def navigate(tab):
    return [str(i) != tab for i in range(5)]


@app.callback(
    Output("scenario", "children"),
    Input("budget", "value"),
    Input("cost", "value"),
    Input("attendance", "value"),
)
def calculate(budget, cost, attendance):
    try:
        events, visits, spent, left = scenario(budget, cost, attendance)
    except ValueError as error:
        return str(error)
    return f"{events:,} events · {visits:,.2f} expected visits · ${spent:,.2f} spent · ${left:,.2f} remaining"


@app.callback(
    Output("comparison", "children"), Output("distribution", "figure"), Input("state", "value")
)
def distribution(state):
    values = [float(r["short_sleep_pct"]) for r in selected(have, state)]
    chart = go.Figure(
        go.Histogram(x=values, xbins=dict(start=20, end=55, size=2), marker_color="#00766d")
    )
    chart.update_layout(xaxis_title="Short sleep (%)", yaxis_title="Counties", height=320)
    if not values:
        return "No estimates", chart
    benchmark = statistics.mean(float(r["short_sleep_pct"]) for r in have)
    chart.add_vline(x=benchmark, line_dash="dot")
    return (
        f"{NAMES.get(state, 'US')} · {statistics.mean(values) - benchmark:+.2f} percentage points versus the national county mean (dotted line).",
        chart,
    )


def display(row, field):
    if field in ("county", "state"):
        return row[field]
    if not row[field]:
        return "Unavailable"
    return format(float(row[field]), ",.0f" if field == "median_income" else ".1f")


def selected(source, state):
    return [r for r in source if not state or r["state"] == state]


@app.callback(Output("stats", "children"), Input("state", "value"))
def describe(state):
    subset = selected(rows, state)
    values = [float(r["short_sleep_pct"]) for r in subset if r["short_sleep_pct"]]
    if not values:
        return "No sleep estimates available"
    return (
        f"{state or 'US'} | {len(values):,} of {len(subset):,} counties with estimates"
        f" | Unweighted mean {statistics.mean(values):.1f}%"
        f" | Median {statistics.median(values):.1f}%"
        f" | Range {min(values):.1f}% to {max(values):.1f}%"
    )


@lru_cache(maxsize=4)
def county_map(state):
    data = sorted(selected(have, state), key=lambda r: -float(r["short_sleep_pct"]))
    mapped = [r for r in data if r["geoid"] in shapes]
    geo = {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "id": r["geoid"], "properties": {}, "geometry": shapes[r["geoid"]]}
            for r in mapped
        ],
    }
    fmap = go.Figure(
        go.Choropleth(
            geojson=geo,
            locations=[r["geoid"] for r in mapped],
            z=[float(r["short_sleep_pct"]) for r in mapped],
            zmin=25,
            zmax=50,
            colorscale="Blues",
            marker_line_width=0.3,
            colorbar_title="%",
            text=[
                f"{r['county']}, {r['state']} · 95% CI {r['ci_low']}–{r['ci_high']}%"
                for r in mapped
            ],
            hovertemplate="%{text}: %{z}%<extra></extra>",
        )
    )
    missing = [r for r in selected(rows, state) if not r["short_sleep_pct"]]
    if missing:
        fmap.add_choropleth(
            geojson=dict(
                type="FeatureCollection",
                features=[
                    dict(type="Feature", id=r["geoid"], properties={}, geometry=shapes[r["geoid"]])
                    for r in missing
                ],
            ),
            locations=[r["geoid"] for r in missing],
            z=[0] * len(missing),
            colorscale=["#999", "#999"],
            showscale=False,
            text=[r["county"] for r in missing],
            hovertemplate="%{text}: missing<extra></extra>",
        )
    if not state or state == "AK":
        fmap.update_geos(scope="usa", visible=False)
    else:
        fmap.update_geos(fitbounds="locations", visible=False)
    fmap.update_layout(title="Short sleep by county", height=520, margin=dict(l=0, r=0, t=40, b=0))

    return fmap


@app.callback(
    Output("map", "figure"),
    Output("scatter", "figure"),
    Output("table", "children"),
    Input("state", "value"),
    Input("metric", "value"),
)
def render_selection(state, metric):
    return update(state, metric, skip_map=ctx.triggered_id == "metric")


def update(state, metric, skip_map=False):
    if metric not in METRICS:
        metric = "poverty_pct"
    data = sorted(selected(have, state), key=lambda r: -float(r["short_sleep_pct"]))
    # A comparison-only update should not resend national GeoJSON.
    fmap = no_update if skip_map else county_map(state)
    pairs = [r for r in data if r[metric]]
    x = [float(r[metric]) for r in pairs]
    y = [float(r["short_sleep_pct"]) for r in pairs]
    few = len(pairs) <= 30
    scatter = go.Figure(
        go.Scatter(
            x=x,
            y=y,
            mode="markers+text" if few else "markers",
            text=[r["county"] for r in pairs],
            textposition="top center",
            marker=dict(size=10 if few else 6, opacity=1 if few else 0.5),
            hovertemplate="%{text}: %{y}%<extra></extra>",
            error_y=dict(
                type="data",
                symmetric=False,
                thickness=1,
                visible=few,
                array=[float(r["ci_high"]) - v for r, v in zip(pairs, y)],
                arrayminus=[v - float(r["ci_low"]) for r, v in zip(pairs, y)],
            ),
        )
    )
    r_text = ""
    if len(set(x)) > 1 and len(set(y)) > 1:
        r_text = f" (r = {statistics.correlation(x, y):.2f}, n = {len(x)})"
        slope, intercept = statistics.linear_regression(x, y)
        scatter.add_scatter(
            x=[min(x), max(x)],
            y=[slope * v + intercept for v in (min(x), max(x))],
            mode="lines",
            line_color="#ba5127",
        )
    else:
        r_text = f" (n = {len(x)}, r unavailable)"
    scatter.update_layout(
        showlegend=False,
        title="Short sleep vs. " + METRICS[metric] + r_text,
        xaxis_title=METRICS[metric],
        yaxis_title="Short sleep (%)",
    )
    cell = {"padding": "4px 10px", "borderBottom": "1px solid #ddd", "textAlign": "left"}
    table = html.Table(
        [
            html.Tr(
                [
                    html.Th(c, style=cell)
                    for c in (
                        "County",
                        "State",
                        "Sleep %",
                        "Low %",
                        "High %",
                        "Poverty %",
                        "Income ($)",
                        "Bachelor’s+ %",
                    )
                ]
            )
        ]
        + [html.Tr([html.Td(display(r, c), style=cell) for c in COLS]) for r in data[:25]]
    )
    return fmap, scatter, table


@app.callback(
    Output("download", "data"),
    Input("export", "n_clicks"),
    State("state", "value"),
    prevent_initial_call=True,
)
def export(clicks, state):
    return download(selected(rows, state), f"county_sleep_{state or 'US'}.csv")


def download(records, filename):
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=rows[0].keys())
    w.writeheader()
    w.writerows(records)
    return dict(content=out.getvalue(), filename=filename)


def review(state, threshold, poverty=0):
    return sorted(
        (
            r
            for r in selected(have, state)
            if float(r["ci_low"]) >= threshold and float(r["poverty_pct"]) >= poverty
        ),
        key=lambda r: -float(r["ci_low"]),
    )


@app.callback(
    Output("review-count", "children"),
    Input("state", "value"),
    Input("threshold", "value"),
    Input("poverty", "value"),
)
def review_count(state, threshold, poverty=0):
    eligible = [r for r in selected(have, state) if float(r["poverty_pct"]) >= poverty]
    above = sum(float(r["short_sleep_pct"]) >= threshold for r in eligible)
    return (
        f"{state or 'US'} | {above:,} of {len(eligible):,} estimates reach {threshold}%. "
        f"{len(review(state, threshold, poverty)):,} also meet the lower-limit rule."
    )


@app.callback(
    Output("review-download", "data"),
    Input("review-export", "n_clicks"),
    State("state", "value"),
    State("threshold", "value"),
    State("poverty", "value"),
    prevent_initial_call=True,
)
def export_review(clicks, state, threshold, poverty=0):
    return download(
        review(state, threshold, poverty), f"review_{state or 'US'}_{threshold}_{poverty}.csv"
    )


@app.callback(
    Output("shortlist", "children"),
    Input("state", "value"),
    Input("threshold", "value"),
    Input("poverty", "value"),
)
def shortlist(state, threshold, poverty):
    result = review(state, threshold, poverty)
    if not result:
        return html.P("No counties meet both thresholds.")
    return grid(
        ["First 10", "State", "Sleep %", "Lower %", "Poverty %", "CI width (wide ≥10 pp)"],
        [
            [
                r[k]
                for k in (
                    "county",
                    "state",
                    "short_sleep_pct",
                    "ci_low",
                    "poverty_pct",
                    "interval_width_flag",
                )
            ]
            for r in result[:10]
        ],
    )


if __name__ == "__main__":
    app.run(debug=False)
