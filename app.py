import csv, io, json, statistics, zipfile
from pathlib import Path
import shapefile
import plotly.graph_objects as go
from dash import Dash, dcc, html, Input, Output, State

with open("data/silver/county_sleep.csv", encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))
have = [r for r in rows if r["short_sleep_pct"]]
STATES = sorted({r["state"] for r in rows})

zpath = sorted(Path("data/bronze").glob("us_counties_*.zip"))[-1]
with zipfile.ZipFile(zpath) as z:
    part = {e: io.BytesIO(z.read(n)) for n in z.namelist() for e in ("shp", "shx", "dbf") if n.endswith("." + e)}
shapes = {s.record["GEOID"]: s.shape.__geo_interface__ for s in shapefile.Reader(**part).iterShapeRecords()}

METRICS = {
    "poverty_pct": "Poverty (%)",
    "median_income": "Median household income ($)",
    "bachelors_plus_pct": "Bachelor's degree or higher (%)",
}
COLS = ["county", "state", "short_sleep_pct", "ci_low", "ci_high", *METRICS]

app = Dash(__name__)
app.title = "Sleep Health Explorer"
server = app.server
app.layout = html.Div(style={"fontFamily": "Segoe UI, sans-serif", "maxWidth": "1100px", "margin": "auto", "padding": "16px"}, children=[
    html.H1("Sleep Health: US Counties"),
    html.P("Share of adults sleeping less than 7 hours (age-adjusted model estimate, 2022)."),
    html.Label("State (empty = all US)"),
    dcc.Dropdown(id="state", options=STATES, value="MA"),
    html.Label("Compare with"),
    dcc.Dropdown(id="metric", options=[{"label": v, "value": k} for k, v in METRICS.items()], value="poverty_pct", clearable=False),
    dcc.Loading(html.Div([dcc.Graph(id="map"), dcc.Graph(id="scatter")])),
    html.Button("Export CSV", id="export"), dcc.Download(id="download"),
    html.H3("Highest short sleep (top 25)"),
    html.Div(id="table", style={"overflowX": "auto"}),
    html.H3("Methods and data quality"),
    html.P(f"Counties: {len(rows)}. Without a sleep estimate: {len(rows) - len(have)}. "
           f"Matched with ACS: {sum(r['acs_matched'] == 'yes' for r in rows)}. "
           f"With a map shape: {sum(r['geoid'] in shapes for r in rows)}."),
    html.P("Sources: CDC PLACES 2025 release; Census ACS 5-year 2018-2022; Census 2022 county boundaries."),
    html.P("Area-level associations are not causal or individual-level. PLACES estimates are modelled partly "
           "from ACS inputs. Short sleep is not a diagnosis of insomnia."),
])

def selected(source, state):
    return [r for r in source if not state or r["state"] == state]

@app.callback(Output("map", "figure"), Output("scatter", "figure"), Output("table", "children"),
              Input("state", "value"), Input("metric", "value"))
def update(state, metric):
    data = sorted(selected(have, state), key=lambda r: -float(r["short_sleep_pct"]))
    mapped = [r for r in data if r["geoid"] in shapes]
    geo = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "id": r["geoid"], "properties": {}, "geometry": shapes[r["geoid"]]} for r in mapped]}
    fmap = go.Figure(go.Choropleth(
        geojson=geo, locations=[r["geoid"] for r in mapped], z=[float(r["short_sleep_pct"]) for r in mapped],
        colorscale="Blues", marker_line_width=0.3, colorbar_title="%",
        text=[f"{r['county']}, {r['state']}" for r in mapped], hovertemplate="%{text}: %{z}%<extra></extra>"))
    if state in (None, "AK"):
        fmap.update_geos(scope="usa")
    else:
        fmap.update_geos(fitbounds="locations", visible=False)
    fmap.update_layout(title="Short sleep by county", height=520, margin=dict(l=0, r=0, t=40, b=0))

    pairs = [r for r in data if r[metric]]
    x = [float(r[metric]) for r in pairs]
    y = [float(r["short_sleep_pct"]) for r in pairs]
    few = len(pairs) <= 30
    scatter = go.Figure(go.Scatter(
        x=x, y=y, mode="markers+text" if few else "markers",
        text=[r["county"] for r in pairs], textposition="top center",
        marker=dict(size=10 if few else 6, opacity=1 if few else 0.5),
        hovertemplate="%{text}: %{y}%<extra></extra>",
        error_y=dict(type="data", symmetric=False, thickness=1, visible=few,
                     array=[float(r["ci_high"]) - v for r, v in zip(pairs, y)],
                     arrayminus=[v - float(r["ci_low"]) for r, v in zip(pairs, y)])))
    r_text = ""
    if len(set(x)) > 1 and len(set(y)) > 1:
        r_text = f" (r = {statistics.correlation(x, y):.2f}, n = {len(x)})"
    scatter.update_layout(title="Short sleep vs. " + METRICS[metric] + r_text,
                          xaxis_title=METRICS[metric], yaxis_title="Short sleep (%)")
    cell = {"padding": "4px 10px", "borderBottom": "1px solid #ddd", "textAlign": "left"}
    table = html.Table([html.Tr([html.Th(c, style=cell) for c in COLS])] +
                       [html.Tr([html.Td(r[c], style=cell) for c in COLS]) for r in data[:25]])
    return fmap, scatter, table

@app.callback(Output("download", "data"), Input("export", "n_clicks"), State("state", "value"), prevent_initial_call=True)
def export(clicks, state):
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=rows[0].keys())
    w.writeheader()
    w.writerows(selected(rows, state))
    return dict(content=out.getvalue(), filename=f"county_sleep_{state or 'US'}.csv")

if __name__ == "__main__":
    app.run(debug=False)
