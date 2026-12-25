from datetime import date
import numpy as np
import streamlit as st

try:
    from core.storage import persist_predictions_log
except Exception:
    persist_predictions_log = None


def _extract_teams(league_df) -> list[str]:
    if league_df is None or getattr(league_df, "empty", True):
        return []
    teams = set()
    for col in ("HomeTeam", "AwayTeam", "Home Team", "Away Team", "Home", "Away", "home_team", "away_team"):
        if col in league_df.columns:
            teams.update(league_df[col].dropna().astype(str).str.strip().tolist())
    teams.discard("")
    return sorted(teams)


def _fmt_1x2(p) -> str:
    if isinstance(p, (list, tuple, np.ndarray)) and len(p) >= 3:
        return f"{p[0]*100:.0f}% / {p[1]*100:.0f}% / {p[2]*100:.0f}%"
    if isinstance(p, dict):
        h = p.get("H", p.get("1", 0.0))
        d = p.get("D", p.get("X", 0.0))
        a = p.get("A", p.get("2", 0.0))
        return f"{h*100:.0f}% / {d*100:.0f}% / {a*100:.0f}%"
    return "—"


def _fmt_pair(p) -> str:
    if isinstance(p, (list, tuple, np.ndarray)) and len(p) >= 2:
        return f"{p[0]*100:.0f}% / {p[1]*100:.0f}%"
    if isinstance(p, dict):
        keys = list(p.keys())
        a, b = p.get(keys[0], 0.0), p.get(keys[1], 0.0)
        return f"{a*100:.0f}% / {b*100:.0f}%"
    return "—"


def _compute_probs(bundle: dict, home: str, away: str) -> dict:
    # لو الـ bundle فيه دالة توقع جاهزة استخدمها مباشرة
    predict_fn = bundle.get("predict_fn")
    if callable(predict_fn):
        res = predict_fn(bundle, home, away)
        if isinstance(res, dict):
            return res

    # Fallback آمن من مصفوفة الأهداف لو كانت موجودة داخل الـ bundle
    matrix = bundle.get("score_matrix") or bundle.get("goals_matrix")
    if matrix is not None:
        mat = np.asarray(matrix, dtype=float)
        if mat.ndim == 2 and mat.size > 0:
            mat = mat / np.sum(mat)
            h_win = float(np.tril(mat, -1).sum())
            draw = float(np.trace(mat))
            a_win = float(np.triu(mat, 1).sum())

            btts_y = float(mat[1:, 1:].sum())
            idx = np.add.outer(np.arange(mat.shape[0]), np.arange(mat.shape[1]))
            ou25_o = float(mat[idx > 2].sum())
            ou35_o = float(mat[idx > 3].sum())
            ou45_o = float(mat[idx > 4].sum())

            return {
                "p_1x2": _fmt_1x2([h_win, draw, a_win]),
                "p_btts": _fmt_pair([btts_y, 1.0 - btts_y]),
                "p_ou25": _fmt_pair([ou25_o, 1.0 - ou25_o]),
                "p_ou35": _fmt_pair([ou35_o, 1.0 - ou35_o]),
                "p_ou45": _fmt_pair([ou45_o, 1.0 - ou45_o]),
            }

    return {
        "p_1x2": "—",
        "p_btts": "—",
        "p_ou25": "—",
        "p_ou35": "—",
        "p_ou45": "—",
    }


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
    teams = _extract_teams(leagues[league].get("df"))
    col_home, col_away = st.columns(2)
    with col_home:
        home_team = st.selectbox("Home", teams or ["Home Team"], key="mp_home")
    with col_away:
        away_choices = [t for t in teams if t != home_team] if len(teams) > 1 else teams
        away_team = st.selectbox("Away", away_choices or ["Away Team"], key="mp_away")

    bundle = trained.get(league)
    if not bundle:
        st.info("Train this league in Page 2 first.")
        return

    if st.button("Predict & Save to Log", type="primary", use_container_width=True):
        probs = _compute_probs(bundle, home_team, away_team)
        record = {
            "league": league,
            "date": match_date.isoformat(),
            "home": home_team,
            "away": away_team,
            "p_1x2": probs.get("p_1x2", "—"),
            "p_btts": probs.get("p_btts", "—"),
            "p_ou25": probs.get("p_ou25", "—"),
            "p_ou35": probs.get("p_ou35", "—"),
            "p_ou45": probs.get("p_ou45", "—"),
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
            m1, m2, m3 = st.columns(3)
            m1.metric("1X2 (H/D/A)", last["p_1x2"])
            m2.metric("BTTS (Y/N)", last["p_btts"])
            m3.metric("O/U 2.5", last["p_ou25"])
            n1, n2 = st.columns(2)
            n1.metric("O/U 3.5", last["p_ou35"])
            n2.metric("O/U 4.5", last["p_ou45"])
