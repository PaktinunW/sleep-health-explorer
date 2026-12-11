import csv, io, json, zipfile
from pathlib import Path
import shapefile
import plotly.graph_objects as go
from dash import Dash, dcc, html, Input, Output, State

DATA = Path("data/silver/county_sleep.csv")
with open(DATA, encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))

def num(x):
    return float(x) if x else None

zpath = sorted(Path("data/bronze").glob("counties_*.zip"))[-1]
with zipfile.ZipFile(zpath) as z:
    part = {e: io.BytesIO(z.read(n)) for n in z.namelist() for e in ("shp", "shx", "dbf") if n.endswith("." + e)}
ids = {r["geoid"] for r in rows}
features = [
    {"type": "Feature", "id": s.record["GEOID"], "properties": {}, "geometry": s.shape.__geo_interface__}
    for s in shapefile.Reader(**part).iterShapeRecords() if s.record["GEOID"] in ids
]
geo = {"type": "FeatureCollection", "features": features}

METRICS = {
    "poverty_pct": "Poverty (%)",
    "median_income": "Median household income ($)",
    "bachelors_plus_pct": "Bachelor's degree or higher (%)",
}
COLS = ["county", "short_sleep_pct", "ci_low", "ci_high", *METRICS]

app = Dash(__name__)
app.title = "Sleep Health Explorer"
app.layout = html.Div(style={"fontFamily": "Segoe UI, sans-serif", "maxWidth": "1100px", "margin": "auto", "padding": "16px"}, children=[
    html.H1("Sleep Health: Massachusetts Counties"),
    html.P("Share of adults sleeping less than 7 hours (age-adjusted model estimate, 2022)."),
    html.Label("Counties (empty = all)"),
    dcc.Dropdown(id="counties", multi=True, options=[r["county"] for r in rows]),
    html.Label("Compare with"),
    dcc.Dropdown(id="metric", options=[{"label": v, "value": k} for k, v in METRICS.items()], value="poverty_pct", clearable=False),
    html.Div(style={"display": "flex", "flexWrap": "wrap"}, children=[
        dcc.Graph(id="map", style={"flex": "1 1 500px"}),
        dcc.Graph(id="scatter", style={"flex": "1 1 500px"}),
    ]),
    html.Button("Export CSV", id="export"), dcc.Download(id="download"),
    html.Div(id="table"),
    html.H3("Methods and data quality"),
    html.P(f"Rows: {len(rows)}. Matched with ACS: {sum(r['acs_matched'] == 'yes' for r in rows)}. Map shapes: {len(features)}."),
    html.P("Sources: CDC PLACES 2025 release; Census ACS 5-year 2018-2022; Census 2022 county boundaries."),
    html.P("Area-level associations are not causal or individual-level. PLACES estimates are modelled partly "
           "from ACS inputs. Short sleep is not a diagnosis of insomnia."),
])

def selected(names):
    return [r for r in rows if not names or r["county"] in names]

@app.callback(Output("map", "figure"), Output("scatter", "figure"), Output("table", "children"),
              Input("counties", "value"), Input("metric", "value"))
def update(names, metric):
    data = sorted(selected(names), key=lambda r: -float(r["short_sleep_pct"]))
    values = [float(r["short_sleep_pct"]) for r in data]
    fmap = go.Figure(go.Choropleth(
        geojson=geo, locations=[r["geoid"] for r in data], z=values, colorscale="Blues",
        zmin=min(float(r["short_sleep_pct"]) for r in rows), zmax=max(float(r["short_sleep_pct"]) for r in rows),
        text=[r["county"] for r in data], hovertemplate="%{text}: %{z}%<extra></extra>", colorbar_title="%"))
    fmap.update_geos(fitbounds="locations", visible=False)
    fmap.update_layout(title="Short sleep by county", margin=dict(l=0, r=0, t=40, b=0))
    scatter = go.Figure(go.Scatter(
        x=[num(r[metric]) for r in data], y=values, mode="markers+text",
        text=[r["county"] for r in data], textposition="top center", marker_size=10,
        error_y=dict(type="data", symmetric=False, thickness=1,
                     array=[float(r["ci_high"]) - v for r, v in zip(data, values)],
                     arrayminus=[v - float(r["ci_low"]) for r, v in zip(data, values)])))
    scatter.update_layout(title="Short sleep vs. " + METRICS[metric], xaxis_title=METRICS[metric], yaxis_title="Short sleep (%)")
    cell = {"padding": "4px 12px", "borderBottom": "1px solid #ddd", "textAlign": "left"}
    table = html.Table([html.Tr([html.Th(c, style=cell) for c in COLS])] +
                       [html.Tr([html.Td(r[c], style=cell) for c in COLS]) for r in data])
    return fmap, scatter, table

@app.callback(Output("download", "data"), Input("export", "n_clicks"), State("counties", "value"), prevent_initial_call=True)
def export(clicks, names):
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=rows[0].keys())
    w.writeheader()
    w.writerows(selected(names))
    return dict(content=out.getvalue(), filename="county_sleep.csv")

if __name__ == "__main__":
    app.run(debug=False)
