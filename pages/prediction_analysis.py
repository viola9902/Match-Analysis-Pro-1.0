import streamlit as st
from core.evaluator import build_analysis_tables

def render():
    st.markdown("### 7. Prediction Analysis")
    preds_log = st.session_state.get("predictions_log", [])
    by_market, by_league, matrix = build_analysis_tables(preds_log)

    if by_market.empty:
        st.info("Enter actual match scores inside Predictions Log → Pending to unlock analysis.")
        return

    k1, k2, k3 = st.columns(3)
    k1.metric("Best Market", by_market.iloc[0]["Market"], f"{by_market.iloc[0]['Success_Rate']*100:.1f}%")
    k2.metric("Best League", by_league.iloc[0]["League"], f"{by_league.iloc[0]['Success_Rate']*100:.1f}%")
    k3.metric("Evaluated Checks", int(by_market["Matches"].sum()))

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### Success Rate by Market")
        m_view = by_market.copy()
        m_view["Success_Rate"] = (m_view["Success_Rate"] * 100).round(1).astype(str) + "%"
        m_view["Brier"] = m_view["Brier"].round(3)
        st.dataframe(m_view, use_container_width=True, hide_index=True)
    with c2:
        st.markdown("#### Success Rate by League")
        l_view = by_league.copy()
        l_view["Success_Rate"] = (l_view["Success_Rate"] * 100).round(1).astype(str) + "%"
        st.dataframe(l_view, use_container_width=True, hide_index=True)

    st.markdown("#### League × Market Matrix")
    st.dataframe((matrix * 100).style.format("{:.1f}%", na_rep="—"), use_container_width=True)
