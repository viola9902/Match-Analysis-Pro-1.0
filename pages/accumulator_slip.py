import datetime
import streamlit as st
from core.accumulator import best_picks_from_predictions, calc_slip_success_rate

def render():
    st.markdown("### 4. Accumulator Slip (Predicted Matches)")
    preds_log = st.session_state.get("predictions_log", [])
    trained = st.session_state.get("trained", {})

    if not preds_log:
        st.warning("No predicted matches yet. Save predictions from Page 3 first.")
        return

    st.caption(f"Available in Predicted Matches: **{len(preds_log)}** • Max legs: **5**")
    allowed = st.multiselect(
        "Markets Pool",
        ["1X2", "BTTS", "O/U 2.5", "O/U 3.5", "O/U 4.5"],
        default=["1X2", "BTTS", "O/U 2.5", "O/U 3.5", "O/U 4.5"],
    )

    if st.button("⚡ Build Best Accumulator (Max 5)", type="primary", use_container_width=True):
        ll_map = {}
        for b in trained.values():
            for _, r in b["metrics"].iterrows():
                ll_map[r["Market"]] = float(r["Blend"])

        legs = best_picks_from_predictions(preds_log, max_legs=5, allowed_markets=allowed, market_logloss=ll_map)
        if not legs:
            st.info("No picks matched the selected markets.")
            return

        win_rate, total_odd = calc_slip_success_rate(legs)
        slip_record = {
            "id": datetime.datetime.now().strftime("%Y%m%d-%H%M%S"),
            "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "legs": legs,
            "combined_prob": win_rate,
            "combined_odd": total_odd,
            "status": "Pending",
        }
        st.session_state["current_slip"] = slip_record
        st.session_state.setdefault("accumulator_log", []).insert(0, slip_record)
        st.success(f"Created {len(legs)}-leg slip • Combined Success Rate: {win_rate*100:.2f}%")

    current = st.session_state.get("current_slip")
    if current:
        win_rate, total_odd = calc_slip_success_rate(current["legs"])
        c1, c2, c3 = st.columns(3)
        c1.metric("Legs", f"{len(current['legs'])} / 5")
        c2.metric("Combined Success Rate", f"{win_rate*100:.2f}%")
        c3.metric("Combined Odd", f"{total_odd:.2f}")
        for leg in current["legs"]:
            st.markdown(f"- **{leg['Match']}** ({leg['Date']}) → **{leg['Market']}: {leg['Selection']}** | Prob: **`{leg['Prob']*100:.1f}%`** | Odd: `{leg['Odd']:.2f}`")
