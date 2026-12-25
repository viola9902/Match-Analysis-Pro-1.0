from datetime import date
import numpy as np
import pandas as pd
import streamlit as st

try:
    from core.storage import persist_predictions_log
except Exception:
    persist_predictions_log = None


def _extract_teams(df: pd.DataFrame | None) -> list[str]:
    if df is None or getattr(df, "empty", True):
        return []
    teams = set()
    for h_col, a_col in (("Home", "Away"), ("HomeTeam", "AwayTeam"), ("Home Team", "Away Team")):
        if h_col in df.columns and a_col in df.columns:
            teams.update(df[h_col].dropna().astype(str).str.strip().tolist())
            teams.update(df[a_col].dropna().astype(str).str.strip().tolist())
            break
    teams.discard("")
    return sorted(teams)


def _build_feature_row(df: pd.DataFrame | None, feat_cols: list[str], home: str, away: str) -> np.ndarray:
    if not feat_cols:
        return np.zeros((1, 0), dtype=float)
    row = {c: 0.0 for c in feat_cols}
    if df is not None and not df.empty:
        h_col = "Home" if "Home" in df.columns else ("HomeTeam" if "HomeTeam" in df.columns else None)
        a_col = "Away" if "Away" in df.columns else ("AwayTeam" if "AwayTeam" in df.columns else None)
        if h_col:
            h_rows = df[df[h_col].astype(str) == home]
            if not h_rows.empty:
                last_h = h_rows.iloc[-1]
                for c in feat_cols:
                    if c.startswith(("H_", "Home_")) and c in df.columns and pd.notna(last_h[c]):
                        row[c] = float(last_h[c])
        if a_col:
            a_rows = df[df[a_col].astype(str) == away]
            if not a_rows.empty:
                last_a = a_rows.iloc[-1]
                for c in feat_cols:
                    if c.startswith(("A_", "Away_")) and c in df.columns and pd.notna(last_a[c]):
                        row[c] = float(last_a[c])
    return np.array([[row[c] for c in feat_cols]], dtype=float)


def _blend_market(dc_p: np.ndarray, clf, X: np.ndarray, dc_w: float, is_multi: bool) -> np.ndarray:
    dc_arr = np.asarray(dc_p, dtype=float)
    if clf is None or X.shape[1] == 0:
        return dc_arr
    try:
        xgb_p = clf.predict_proba(X)
        if is_multi:
            xgb_arr = np.asarray(xgb_p[0], dtype=float)
        else:
            p1 = float(xgb_p[0, 1]) if xgb_p.ndim == 2 and xgb_p.shape[1] > 1 else float(xgb_p[0])
            xgb_arr = np.array([1.0 - p1, p1], dtype=float)
        if xgb_arr.shape != dc_arr.shape:
            return dc_arr
        blended = dc_w * dc_arr + (1.0 - dc_w) * xgb_arr
        s = blended.sum()
        return blended / s if s > 0 else dc_arr
    except Exception:
        return dc_arr


def _fmt_probs(arr: np.ndarray) -> str:
    return " / ".join(f"{float(x) * 100:.0f}%" for x in arr)


def _edge_str(prob_val: float, odd_val: float) -> str:
    if odd_val <= 1.0:
        return "—"
    implied = 1.0 / odd_val
    edge = (prob_val - implied) * 100.0
    sign = "+" if edge >= 0 else ""
    return f"Imp {implied*100:.0f}% | {sign}{edge:.1f}%"


def render():
    st.markdown("### 3. Match Predictor")

    leagues = st.session_state.get("leagues", {})
    trained = st.session_state.get("trained", {})

    if not leagues:
        st.warning("Upload a league CSV first in Page 1.")
        return

    # 1) سطر اسم الدوري فقط
    league_names = list(leagues.keys())
    default_idx = (
        league_names.index(st.session_state["active_league"])
        if st.session_state.get("active_league") in league_names
        else 0
    )
    league = st.selectbox("League", league_names, index=default_idx, key="mp_league")
    st.session_state["active_league"] = league

    # 2) خانة التاريخ بجدول اختياري
    match_date = st.date_input("Match Date", value=date.today(), key="mp_date")

    # 3) خانة الفرق: شمال Home، يمين Away
    league_df = leagues[league].get("df")
    teams = _extract_teams(league_df)
    col_home, col_away = st.columns(2)
    with col_home:
        home_team = st.selectbox("Home", teams or ["Home Team"], key="mp_home")
    with col_away:
        away_choices = [t for t in teams if t != home_team] if len(teams) > 1 else teams
        away_team = st.selectbox("Away", away_choices or ["Away Team"], key="mp_away")

    bundle = (
    trained.get(league)
    or trained.get(league.replace(" ", "_"))
    or trained.get(league.replace("_", " "))
)
    if not bundle or not bundle.get("dc"):
        st.info("Train this league in Page 2 first.")
        return

    # إدخال Odds اختياري
    use_odds = st.checkbox("Enter Odds (Optional)", value=False, key="mp_use_odds")
    odds_data = {}
    if use_odds:
        with st.container(border=True):
            o1, o2, o3 = st.columns(3)
            odds_data["h"] = o1.number_input("Odd H", min_value=1.01, max_value=50.0, value=2.10, step=0.05, key="odd_h")
            odds_data["d"] = o2.number_input("Odd D", min_value=1.01, max_value=50.0, value=3.40, step=0.05, key="odd_d")
            odds_data["a"] = o3.number_input("Odd A", min_value=1.01, max_value=50.0, value=3.60, step=0.05, key="odd_a")

            b1, b2, u1, u2 = st.columns(4)
            odds_data["btts_n"] = b1.number_input("BTTS No", min_value=1.01, max_value=50.0, value=1.90, step=0.05, key="odd_btts_n")
            odds_data["btts_y"] = b2.number_input("BTTS Yes", min_value=1.01, max_value=50.0, value=1.90, step=0.05, key="odd_btts_y")
            odds_data["o25_u"] = u1.number_input("U 2.5", min_value=1.01, max_value=50.0, value=1.85, step=0.05, key="odd_u25")
            odds_data["o25_o"] = u2.number_input("O 2.5", min_value=1.01, max_value=50.0, value=1.95, step=0.05, key="odd_o25")

    if st.button("Predict & Save to Log", type="primary", use_container_width=True):
        dc = bundle["dc"]
        xgb_models = bundle.get("xgb") or {}
        feat_cols = bundle.get("feat_cols") or []
        dc_w = float(bundle.get("dc_weight", 0.65))
        full_df = bundle.get("full_df") if bundle.get("full_df") is not None else league_df

        dc_out = dc.predict_markets(home_team, away_team)
        X_row = _build_feature_row(full_df, feat_cols, home_team, away_team)

        p_1x2 = _blend_market(dc_out["1x2"], xgb_models.get("1x2"), X_row, dc_w, is_multi=True)
        p_btts = _blend_market(dc_out["btts"], xgb_models.get("btts"), X_row, dc_w, is_multi=False)
        p_o25 = _blend_market(dc_out["o25"], xgb_models.get("o25"), X_row, dc_w, is_multi=False)
        p_o35 = _blend_market(dc_out["o35"], xgb_models.get("o35"), X_row, dc_w, is_multi=False)
        p_o45 = _blend_market(dc_out["o45"], xgb_models.get("o45"), X_row, dc_w, is_multi=False)

        record = {
            "league": league,
            "date": match_date.isoformat(),
            "home": home_team,
            "away": away_team,
            "xg": [round(float(dc_out["xg"][0]), 2), round(float(dc_out["xg"][1]), 2)],
            "p_1x2": _fmt_probs(p_1x2),
            "p_btts": _fmt_probs(p_btts[::-1]),   # Yes / No
            "p_ou25": _fmt_probs(p_o25[::-1]),   # Over / Under
            "p_ou35": _fmt_probs(p_o35[::-1]),   # Over / Under
            "p_ou45": _fmt_probs(p_o45[::-1]),   # Over / Under
            
            "odds": odds_data if use_odds else None,
            "status": "pending",
            "hg": None,
            "ag": None,
        }

        logs = st.session_state.setdefault("predictions_log", [])
        logs.insert(0, record)
        st.session_state["last_prediction"] = record

        if callable(persist_predictions_log):
            ok, msg = persist_predictions_log(logs)
            if ok:
                st.toast("Saved & synced to GitHub")
            else:
                st.warning(msg)
        else:
            st.success("Saved locally in session.")

    last = st.session_state.get("last_prediction")
    if last:
        with st.container(border=True):
            st.markdown(f"**{last['league']}** • `{last['date']}`")
            st.markdown(f"### {last['home']} vs {last['away']}")
            if last.get("xg"):
                st.caption(f"Expected Goals (DC xG): {last['xg'][0]} - {last['xg'][1]}")

            c1, c2, c3 = st.columns(3)
            c1.metric("1X2 (H/D/A)", last["p_1x2"])
            c2.metric("BTTS (Y/N)", last["p_btts"])
            c3.metric("O/U 2.5 (O/U)", last["p_ou25"])

            c4, c5 = st.columns(2)
            c4.metric("O/U 3.5 (O/U)", last["p_ou35"])
            c5.metric("O/U 4.5 (O/U)", last["p_ou45"])

            if last.get("odds"):
                od = last["odds"]
                p1 = [float(x.replace("%", "")) / 100.0 for x in last["p_1x2"].split("/")]
                st.caption(
                    f"Edge H: {_edge_str(p1[0], od['h'])} | "
                    f"Edge D: {_edge_str(p1[1], od['d'])} | "
                    f"Edge A: {_edge_str(p1[2], od['a'])}"
                )
