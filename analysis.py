import json
import statistics
from hashlib import sha256
from pathlib import Path

from quality import CSV, FEATURES, TARGET, read_snapshot

REPORT = Path(__file__).with_name("evaluation.json")


def fingerprint():
    return sha256(CSV.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def describe(rows):
    import numpy as np
    from scipy.stats import spearmanr

    y = np.array([float(r[TARGET]) for r in rows if r[TARGET]])
    q1, median, q3 = np.percentile(y, [25, 50, 75])
    spread = 1.5 * (q3 - q1)
    result = dict(
        total=len(rows),
        n=len(y),
        mean=y.mean(),
        median=median,
        q1=q1,
        q3=q3,
        outliers=int(((y < q1 - spread) | (y > q3 + spread)).sum()),
    )
    for name in FEATURES:
        x, paired = zip(
            *[(float(r[name]), float(r[TARGET])) for r in rows if r[name] and r[TARGET]]
        )
        result[name] = dict(
            n=len(x),
            excluded=len(rows) - len(x),
            pearson=statistics.correlation(x, paired),
            spearman=float(spearmanr(x, paired)[0]),
        )
    return result


def regression(x, y, groups):
    """OLS slopes per predictor SD and state-clustered CR1 standard errors."""
    import numpy as np

    z = (x - x.mean(axis=0)) / x.std(axis=0)
    design = np.column_stack([np.ones(len(x)), z])
    bread = np.linalg.inv(design.T @ design)
    beta = bread @ design.T @ y
    errors = y - design @ beta
    scores = np.array([design[groups == g].T @ errors[groups == g] for g in np.unique(groups)])
    n, k = design.shape
    m = len(scores)
    covariance = bread @ scores.T @ scores @ bread * m / (m - 1) * (n - 1) / (n - k)
    vif = np.diag(np.linalg.inv(np.corrcoef(z.T)))
    return dict(
        intercept=beta[0],
        r2=1 - errors.var() / y.var(),
        slopes=dict(zip(FEATURES, beta[1:])),
        se=dict(zip(FEATURES, np.sqrt(covariance.diagonal())[1:])),
        vif=dict(zip(FEATURES, vif)),
    )


def evaluate(rows, full=False):
    import numpy as np
    from sklearn.linear_model import Ridge
    from sklearn.model_selection import LeaveOneGroupOut
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    complete = [r for r in rows if all(r[k] not in ("", None) for k in (*FEATURES, TARGET))]
    x = np.array([[float(r[k]) for k in FEATURES] for r in complete])
    y = np.array([float(r[TARGET]) for r in complete])
    groups = [r["state"] for r in complete]
    if full:
        return benchmark(rows, complete, x, y, np.array(groups))
    predictions = np.empty_like(y)
    baseline = np.empty_like(y)
    for train, test in LeaveOneGroupOut().split(x, y, groups):
        model = make_pipeline(StandardScaler(), Ridge(alpha=1.0))
        model.fit(x[train], y[train])
        predictions[test] = model.predict(x[test])
        baseline[test] = y[train].mean()
    return dict(
        n=len(y),
        groups=len(set(groups)),
        mae=float(abs(y - predictions).mean()),
        baseline=float(abs(y - baseline).mean()),
        correlations={
            name: statistics.correlation(col.tolist(), y.tolist())
            for name, col in zip(FEATURES, x.T)
        },
    )


def summary():
    if REPORT.exists():
        report = json.loads(REPORT.read_text())
        if report["snapshot"] == fingerprint():
            return (
                f"National benchmark | {report['n']:,} complete counties across "
                f"{report['groups']} jurisdictions. Holding out one state or DC at a time, "
                f"mean absolute error was {report['mae']:.2f} percentage points for ridge "
                f"regression and {report['baseline']:.2f} for the training mean. "
                "Inputs are poverty, household income and education. State filters do not change this benchmark."
            )
    return "Benchmark unavailable for this snapshot. Run python analysis.py."


def benchmark(rows, complete, x, y, groups):
    import platform
    from datetime import datetime, timezone

    import numpy as np
    import scipy
    import sklearn
    from sklearn.dummy import DummyRegressor
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.linear_model import LinearRegression, Ridge
    from sklearn.metrics import r2_score
    from sklearn.model_selection import LeaveOneGroupOut
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    models = dict(
        mean=DummyRegressor(),
        linear=LinearRegression(),
        ridge=Ridge(alpha=1),
        forest=RandomForestRegressor(n_estimators=50, min_samples_leaf=8, random_state=42),
    )
    preds = {key: np.empty_like(y) for key in models}
    for train, test in LeaveOneGroupOut().split(x, y, groups):
        for name, estimator in models.items():
            pipe = make_pipeline(StandardScaler(), estimator)
            pipe.fit(x[train], y[train])
            preds[name][test] = pipe.predict(x[test])
    metrics = {}
    for name, pred in preds.items():
        err = pred - y
        metrics[name] = dict(
            mae=np.abs(err).mean(),
            rmse=np.sqrt((err**2).mean()),
            r2=r2_score(y, pred),
            outside=int(((pred < 0) | (pred > 100)).sum()),
        )
    base = metrics["mean"]["mae"]
    gain = base - metrics["ridge"]["mae"]
    residual = y - preds["ridge"]
    states = {}
    for state in np.unique(groups):
        idx = groups == state
        states[str(state)] = dict(
            n=int(idx.sum()),
            mean=y[idx].mean(),
            residual=residual[idx].mean(),
            mae=np.abs(residual[idx]).mean(),
        )
    # Refit the prespecified model only after out-of-fold scoring. Portable JSON, no pickle.
    scaler = StandardScaler().fit(x)
    ridge = Ridge().fit(scaler.transform(x), y)
    return dict(
        snapshot=fingerprint(),
        source="local CSV",
        utc=datetime.now(timezone.utc).isoformat(),
        python=platform.python_version(),
        sklearn=sklearn.__version__,
        numpy=np.__version__,
        scipy=scipy.__version__,
        features=FEATURES,
        seed=42,
        split="leave one state or DC out",
        n=len(y),
        excluded=len(rows) - len(y),
        groups=len(states),
        states=states,
        metrics=metrics,
        mae=metrics["ridge"]["mae"],
        baseline=base,
        gain=gain,
        relative_gain=gain / base,
        correlations=dict(zip(FEATURES, np.corrcoef(x.T, y)[:-1, -1])),
        US=describe(rows),
        MA=describe([r for r in rows if r["state"] == "MA"]),
        regression=regression(x, y, groups),
        model=dict(
            mean=scaler.mean_.tolist(),
            scale=scaler.scale_.tolist(),
            weights=ridge.coef_.tolist(),
            intercept=ridge.intercept_,
        ),
        predictions=[
            dict(
                geoid=r["geoid"],
                state=r["state"],
                actual=y[i],
                residual=residual[i],
                **{k: v[i] for k, v in preds.items()},
            )
            for i, r in enumerate(complete)
        ],
    )


def main():
    from sources import atomic

    report = evaluate(read_snapshot(), full=True)
    atomic(REPORT, (json.dumps(report, allow_nan=False) + "\n").encode())
    print(summary())
    for key in ("US", "MA", "regression", "metrics", "gain", "relative_gain"):
        print(key, report[key])


if __name__ == "__main__":
    main()
