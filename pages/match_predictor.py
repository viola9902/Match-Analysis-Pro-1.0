import base64
from pathlib import Path
import streamlit as st
from core.accumulator import devig_probs, evaluate_pick, record_match_prediction

def _img_src(crest_bytes):
    if not crest_bytes:
        return "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='64' height='64'><rect width='64' height='64' rx='16' fill='%231d4ed8'/><text x='32' y='40' font-size='20' fill='white' text-anchor='middle' font-family='sans-serif'>LG</text></svg>"
    return "data:image/png;base64," + base64.b64encode(crest_bytes).decode()

def _add_to_slip(pick):
    slip = st.session_state.setdefault("slip_items", [])
    slip = [x for x in slip if x["match_id"] != pick["match_id"]]
    slip.append(pick)
    st.session_state["slip_items"] = slip

def _save_prediction(record):
    logs = st.session_state.setdefault("predictions_log", [])
    logs = [x for x in logs if x["match_id"] != record["match_id"]]
    logs.insert(0, record)
    st.session_state["predictions_log"] = logs

def _market_card(title, rows, key_prefix, meta, use_devig=True):
    st.markdown(f'<div class="ma-market-card"><div style="font-weight:700;margin-bottom:8px;">{title}</div>', unsafe_allow_html=True)
    odds_entered = []
    for label, prob, odd_default in rows:
        pct = prob * 100.0
        c_lbl, c_odd = st.columns([2.2, 1])
        with c_lbl:
            st.markdown(f"**{label}** — `{pct:.1f}%` (Fair: `{1/max(prob,1e-4):.2f}`)")
            st.markdown(f'<div class="ma-bar-bg"><div class="ma-bar-fill" style="width:{pct:.1f}%;background:#38bdf8;"></div></div>', unsafe_allow_html=True)
        with c_odd:
            odd = st.number_input("Odd", min_value=1.01, value=float(odd_default), step=0.05, key=f"{key_prefix}_{label}")
        odds_entered.append(odd)

    fair_probs = devig_probs(odds_entered) if use_devig else [1.0 / o for o in odds_entered]
    for (label, prob, _), odd, f_prob in zip(rows, odds_entered, fair_probs):
        pick = evaluate_pick(
            meta["match_id"], meta["league"], meta["date"],
            meta["home"], meta["away"], meta["market"],
            label, prob, odd, fair_market_prob=f_prob if use_devig else None
        )
        cls = "ma-edge-pos" if pick["Edge %"] > 0 else "ma-edge-neg"
        r1, r2 = st.columns([3.2, 1])
        r1.markdown(f'<span class="{cls}">Edge: {pick["Edge %"]:+.1f}%</span> • EV: {pick["EV %"]:+.1f}%', unsafe_allow_html=True)
        if r2.button("+ Slip", key=f"btn_{key_prefix}_{label}", use_container_width=True):
            _add_to_slip(pick)
            st.toast(f"Added: {label} ({odd:.2f})")
    st.markdown("</div>", unsafe_allow_html=True)

def render():
    trained = st.session_state.get("trained", {})
    leagues = st.session_state.get("leagues", {})
    if not trained:
        st.warning("Train a league first in Page 2.")
        return

    league_names = list(trained.keys())
    default_idx = league_names.index(st.session_state.get("active_league", league_names[0])) if st.session_state.get("active_league") in league_names else 0
    s1, s2 = st.columns([2, 1])
    league = s1.selectbox("League", league_names, index=default_idx)
    use_devig = s2.toggle("De-vig Odds", value=True)

    bundle = trained[league]
    full_df = bundle["full_df"]
    teams = sorted(set(full_df["Home"]).union(set(full_df["Away"])))
    upcoming = full_df[~full_df["Played"]].copy()

    use_upcoming = st.toggle("Upcoming Autofill", value=len(upcoming) > 0)
    if use_upcoming and len(upcoming) > 0:
        upcoming["Label"] = upcoming["Date"].dt.strftime("%Y-%m-%d") + " | " + upcoming["Home"] + " vs " + upcoming["Away"]
        sel = st.selectbox("Select Upcoming Match", upcoming["Label"].tolist())
        row = upcoming[upcoming["Label"] == sel].iloc[0]
        home, away, m_date = row["Home"], row["Away"], str(row["Date"])[:10]
        X_row = row[bundle["feat_cols"]].values.reshape(1, -1)
    else:
        c1, c_swap, c2 = st.columns([4, 1, 4])
        st.session_state.setdefault("swap_flag", False)
        if c_swap.button("⇄ Swap", use_container_width=True):
            st.session_state["swap_flag"] = not st.session_state["swap_flag"]
        idx_a, idx_b = (1, 0) if st.session_state["swap_flag"] else (0, min(1, len(teams) - 1))
        home = c1.selectbox("Home Team", teams, index=min(idx_a, len(teams) - 1))
        away = c2.selectbox("Away Team", teams, index=min(idx_b, len(teams) - 1))
        ref = full_df[(full_df["Home"] == home) | (full_df["Away"] == away)].iloc[-1]
        m_date = str(ref["Date"])[:10]
        X_row = ref[bundle["feat_cols"]].values.reshape(1, -1)

    if home == away:
        st.warning("Home and Away teams must be different.")
        return

    w = bundle["dc_weight"]
    dc_p = bundle["dc"].predict_markets(home, away)
    def blend(k): return w * dc_p[k] + (1 - w) * bundle["xgb"][k].predict_proba(X_row)[0]

    probs = {
        "1x2": blend("1x2"),
        "btts": blend("btts"),
        "o25": blend("o25"),
        "o35": blend("o35"),
        "o45": blend("o45"),
    }

    banner_html = (
        Path("assets/html/matchup_banner.html").read_text(encoding="utf-8")
        .replace("{{CREST_SRC}}", _img_src(leagues.get(league, {}).get("crest")))
        .replace("{{LEAGUE_NAME}}", league).replace("{{MATCH_DATE}}", m_date)
        .replace("{{HOME_TEAM}}", home).replace("{{AWAY_TEAM}}", away)
        .replace("{{DC_PCT}}", str(int(w * 100))).replace("{{XGB_PCT}}", str(int((1 - w) * 100)))
        .replace("{{HOME_XG}}", f"{dc_p['xg'][0]:.2f}").replace("{{AWAY_XG}}", f"{dc_p['xg'][1]:.2f}")
    )
    st.markdown(banner_html, unsafe_allow_html=True)

    match_id = f"{league}_{m_date}_{home}_{away}"
    if st.button("💾 Save to Predictions Log", type="primary", use_container_width=True):
        rec = record_match_prediction(match_id, league, m_date, home, away, dc_p["xg"], probs)
        _save_prediction(rec)
        st.success(f"Saved {home} vs {away} to Predictions Log (Pending).")

    base_meta = {"match_id": match_id, "league": league, "date": m_date, "home": home, "away": away}
    col_a, col_b = st.columns(2)
    with col_a:
        _market_card("MARKET 1 • 1X2", [(f"Home ({home})", probs["1x2"][0], 2.10), ("Draw (X)", probs["1x2"][1], 3.30), (f"Away ({away})", probs["1x2"][2], 3.40)], f"{match_id}_1x2", {**base_meta, "market": "1X2"}, use_devig)
        _market_card("MARKET 2 • BTTS", [("BTTS Yes", probs["btts"][1], 1.85), ("BTTS No", probs["btts"][0], 1.95)], f"{match_id}_btts", {**base_meta, "market": "BTTS"}, use_devig)
    with col_b:
        _market_card("MARKET 3 • OVER / UNDER 2.5", [("Over 2.5", probs["o25"][1], 1.95), ("Under 2.5", probs["o25"][0], 1.85)], f"{match_id}_o25", {**base_meta, "market": "O/U 2.5"}, use_devig)
        _market_card("MARKET 4 • OVER / UNDER 3.5", [("Over 3.5", probs["o35"][1], 3.10), ("Under 3.5", probs["o35"][0], 1.35)], f"{match_id}_o35", {**base_meta, "market": "O/U 3.5"}, use_devig)
        _market_card("MARKET 5 • OVER / UNDER 4.5", [("Over 4.5", probs["o45"][1], 5.50), ("Under 4.5", probs["o45"][0], 1.14)], f"{match_id}_o45", {**base_meta, "market": "O/U 4.5"}, use_devig)
