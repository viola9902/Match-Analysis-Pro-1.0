import streamlit as st
from core.evaluator import attach_actual_result

def _render_card(rec, is_pending: bool):
    p = rec["probs"]
    actual_txt = f" • FT: **{rec['actual_score']['hg']}–{rec['actual_score']['ag']}**" if (not is_pending and rec.get("actual_score")) else ""
    st.markdown(
        f'''
        <div class="ma-market-card">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong>{rec['Match']}</strong>
            <span class="ma-sub">{rec['Date']} • {rec['League']}{actual_txt}</span>
          </div>
          <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px;font-size:0.82rem;margin-top:8px;">
            <div>1X2: <b>{p['1X2_H']*100:.0f}%/{p['1X2_D']*100:.0f}%/{p['1X2_A']*100:.0f}%</b></div>
            <div>BTTS: <b>{p['BTTS_Y']*100:.0f}%/{p['BTTS_N']*100:.0f}%</b></div>
            <div>O/U 2.5: <b>{p['O25_O']*100:.0f}%/{p['O25_U']*100:.0f}%</b></div>
            <div>O/U 3.5: <b>{p['O35_O']*100:.0f}%/{p['O35_U']*100:.0f}%</b></div>
            <div>O/U 4.5: <b>{p['O45_O']*100:.0f}%/{p['O45_U']*100:.0f}%</b></div>
          </div>
        </div>
        ''',
        unsafe_allow_html=True,
    )

    if is_pending:
        c1, c2, c3 = st.columns([1, 1, 1.4])
        hg = c1.number_input("HG", min_value=0, max_value=20, value=0, key=f"hg_{rec['match_id']}")
        ag = c2.number_input("AG", min_value=0, max_value=20, value=0, key=f"ag_{rec['match_id']}")
        if c3.button("Save & Move to Done", key=f"done_{rec['match_id']}", use_container_width=True):
            attach_actual_result(rec, int(hg), int(ag))
            st.rerun()
    elif rec.get("market_hits"):
        st.caption(f"Match Success: **{rec.get('match_hit_rate', 0.0)*100:.0f}%** ({rec.get('match_hits_count', 0)}/5)")
        cols = st.columns(2)
        for idx, (mkt, info) in enumerate(rec["market_hits"].items()):
            icon = "✅" if info["top_pick_hit"] else "❌"
            with cols[idx % 2]:
                st.markdown(f"{icon} **{mkt}**: Pred `{info['predicted_label']}` ({info['predicted_prob']*100:.0f}%) → Actual `{info['actual_label']}`")

def render():
    st.markdown("### 5. Predictions Log")
    logs = st.session_state.get("predictions_log", [])
    if not logs:
        st.info("No saved predictions yet.")
        return

    leagues = ["All"] + sorted({x["League"] for x in logs})
    league_filter = st.selectbox("League Filter", leagues, key="pred_log_league")
    scoped = [x for x in logs if league_filter == "All" or x["League"] == league_filter]

    pending = [x for x in scoped if x.get("status", "Pending") != "Done"]
    done = [x for x in scoped if x.get("status") == "Done"]

    t_pend, t_done = st.tabs([f"⏳ Pending ({len(pending)})", f"✅ Done ({len(done)})"])
    with t_pend:
        for rec in pending:
            _render_card(rec, True)
    with t_done:
        for rec in done:
            _render_card(rec, False)
