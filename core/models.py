import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import poisson
from sklearn.metrics import log_loss
from xgboost import XGBClassifier

class DixonColesModel:
    def __init__(self, max_goals: int = 6):
        self.max_goals = max_goals
        self.teams = []
        self.idx = {}
        self.attack = None
        self.defence = None
        self.home_adv = 0.2
        self.rho = -0.05

    def fit(self, played_df: pd.DataFrame):
        self.teams = sorted(set(played_df["Home"]).union(set(played_df["Away"])))
        self.idx = {t: i for i, t in enumerate(self.teams)}
        n = len(self.teams)

        h_idx = played_df["Home"].map(self.idx).values
        a_idx = played_df["Away"].map(self.idx).values
        hg = played_df["HG"].astype(int).values
        ag = played_df["AG"].astype(int).values

        x0 = np.concatenate([np.zeros(n), np.zeros(n), [0.2, -0.05]])
        bounds = [(-2.0, 2.0)] * (2 * n) + [(-0.5, 1.0), (-0.3, 0.3)]

        def nll(params):
            att = params[:n]
            dfn = params[n:2*n]
            ha, rho = params[2*n], params[2*n + 1]
            lam = np.exp(np.clip(att[h_idx] + dfn[a_idx] + ha, -4, 4))
            mu = np.exp(np.clip(att[a_idx] + dfn[h_idx], -4, 4))
            p_h = poisson.pmf(hg, lam)
            p_a = poisson.pmf(ag, mu)
            tau = np.ones_like(lam)
            m00 = (hg == 0) & (ag == 0)
            m10 = (hg == 1) & (ag == 0)
            m01 = (hg == 0) & (ag == 1)
            m11 = (hg == 1) & (ag == 1)
            tau[m00] = np.clip(1.0 - lam[m00] * mu[m00] * rho, 1e-6, 2.0)
            tau[m10] = np.clip(1.0 + mu[m10] * rho, 1e-6, 2.0)
            tau[m01] = np.clip(1.0 + lam[m01] * rho, 1e-6, 2.0)
            tau[m11] = np.clip(1.0 - rho, 1e-6, 2.0)
            prob = np.clip(p_h * p_a * tau, 1e-9, 1.0)
            reg = 0.01 * (np.sum(att**2) + np.sum(dfn**2))
            return -np.sum(np.log(prob)) + reg

        res = minimize(nll, x0, method="L-BFGS-B", bounds=bounds)
        att = res.x[:n]
        dfn = res.x[n:2*n]
        self.attack = att - np.mean(att)
        self.defence = dfn - np.mean(dfn)
        self.home_adv = float(res.x[2*n])
        self.rho = float(res.x[2*n + 1])
        return self

    def predict_markets(self, home: str, away: str) -> dict:
        ih = self.idx.get(home)
        ia = self.idx.get(away)
        if ih is None or ia is None:
            lam, mu = 1.35, 1.15
        else:
            lam = float(np.exp(np.clip(self.attack[ih] + self.defence[ia] + self.home_adv, -4, 4)))
            mu = float(np.exp(np.clip(self.attack[ia] + self.defence[ih], -4, 4)))

        g = np.arange(self.max_goals + 1)
        mat = np.outer(poisson.pmf(g, lam), poisson.pmf(g, mu))
        mat[0, 0] *= max(1.0 - lam * mu * self.rho, 1e-6)
        mat[1, 0] *= max(1.0 + mu * self.rho, 1e-6)
        mat[0, 1] *= max(1.0 + lam * self.rho, 1e-6)
        mat[1, 1] *= max(1.0 - self.rho, 1e-6)
        mat = mat / mat.sum()

        p_h = float(np.tril(mat, -1).sum())
        p_d = float(np.trace(mat))
        p_a = float(np.triu(mat, 1).sum())

        btts_y = float(mat[1:, 1:].sum())
        btts_n = float(max(0.0, 1.0 - btts_y))

        totals = np.add.outer(g, g)
        def ou(line):
            p_over = float(mat[totals > line].sum())
            return np.array([max(0.0, 1.0 - p_over), p_over])

        return {
            "xg": (lam, mu),
            "1x2": np.array([p_h, p_d, p_a]),
            "btts": np.array([btts_n, btts_y]),
            "o25": ou(2.5),
            "o35": ou(3.5),
            "o45": ou(4.5),
        }

def _make_xgb(num_class=None):
    if num_class:
        return XGBClassifier(
            n_estimators=120, max_depth=3, learning_rate=0.05,
            subsample=0.85, colsample_bytree=0.85, eval_metric="mlogloss",
            objective="multi:softprob", num_class=num_class, random_state=42
        )
    return XGBClassifier(
        n_estimators=120, max_depth=3, learning_rate=0.05,
        subsample=0.85, colsample_bytree=0.85, eval_metric="logloss",
        random_state=42
    )

def train_hybrid_bundle(feat_df: pd.DataFrame, feat_cols: list, test_frac: float = 0.15, dc_weight: float = 0.65):
    played = feat_df[feat_df["Played"]].copy().reset_index(drop=True)
    split_idx = max(10, int(len(played) * (1.0 - test_frac)))
    train_df = played.iloc[:split_idx]
    test_df = played.iloc[split_idx:]

    dc = DixonColesModel().fit(train_df)
    X_tr = train_df[feat_cols].values
    X_te = test_df[feat_cols].values

    y_1x2_tr = np.where(train_df["HG"] > train_df["AG"], 0, np.where(train_df["HG"] == train_df["AG"], 1, 2))
    y_1x2_te = np.where(test_df["HG"] > test_df["AG"], 0, np.where(test_df["HG"] == test_df["AG"], 1, 2))

    tot_tr = train_df["HG"] + train_df["AG"]
    tot_te = test_df["HG"] + test_df["AG"]

    targets = {
        "1x2": (y_1x2_tr, y_1x2_te, 3),
        "btts": (((train_df["HG"] > 0) & (train_df["AG"] > 0)).astype(int).values,
                 ((test_df["HG"] > 0) & (test_df["AG"] > 0)).astype(int).values, None),
        "o25": ((tot_tr >= 3).astype(int).values, (tot_te >= 3).astype(int).values, None),
        "o35": ((tot_tr >= 4).astype(int).values, (tot_te >= 4).astype(int).values, None),
        "o45": ((tot_tr >= 5).astype(int).values, (tot_te >= 5).astype(int).values, None),
    }

    xgb_models = {}
    metrics_rows = []
    label_map = {"1x2": "1X2", "btts": "BTTS", "o25": "O/U 2.5", "o35": "O/U 3.5", "o45": "O/U 4.5"}

    for key, (y_tr, y_te, nc) in targets.items():
        clf = _make_xgb(num_class=nc)
        clf.fit(X_tr, y_tr)
        xgb_models[key] = clf

        dc_preds = np.vstack([dc.predict_markets(r.Home, r.Away)[key] for r in test_df.itertuples()])
        xgb_preds = clf.predict_proba(X_te)
        if nc is None and xgb_preds.ndim == 2:
            xgb_preds = xgb_preds[:, 1]
            xgb_preds = np.column_stack([1.0 - xgb_preds, xgb_preds])
        blend_preds = dc_weight * dc_preds + (1.0 - dc_weight) * xgb_preds

        labels = [0, 1, 2] if nc else [0, 1]
        ll_dc = log_loss(y_te, dc_preds, labels=labels)
        ll_xgb = log_loss(y_te, xgb_preds, labels=labels)
        ll_bl = log_loss(y_te, blend_preds, labels=labels)
        metrics_rows.append({"Market": label_map[key], "DC": round(ll_dc, 3), "XGB": round(ll_xgb, 3), "Blend": round(ll_bl, 3)})

    dc_full = DixonColesModel().fit(played)
    xgb_full = {}
    for key, (y_tr, y_te, nc) in targets.items():
        clf = _make_xgb(num_class=nc)
        clf.fit(played[feat_cols].values, np.concatenate([y_tr, y_te]))
        xgb_full[key] = clf

    return {
        "dc": dc_full,
        "xgb": xgb_full,
        "feat_cols": feat_cols,
        "dc_weight": dc_weight,
        "full_df": feat_df,
        "metrics": pd.DataFrame(metrics_rows),
    }
