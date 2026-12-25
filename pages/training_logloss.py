import streamlit as st
from core.data_loader import build_features
from core.models import train_hybrid_bundle
from core.storage import persist_trained_bundle


def render():
    st.markdown("### 2. Training & Log-Loss")
    leagues = st.session_state.get("leagues", {})
    if not leagues:
        st.warning("Upload a league CSV first in Page 1.")
        return

    league = st.selectbox("League", list(leagues.keys()))
    c1, c2, c3 = st.columns(3)
    test_frac = c1.slider("Test Split", 0.10, 0.35, 0.15, 0.05)
    dc_weight = c2.slider("Dixon-Coles Weight", 0.0, 1.0, 0.65, 0.05)
    window = c3.number_input("Rolling Window", min_value=3, max_value=15, value=5)

    if st.button("Train Models & Compute Log-Loss", type="primary", use_container_width=True):
        with st.spinner("Training Dixon-Coles + XGBoost..."):
            feat_df, feat_cols = build_features(leagues[league]["df"], window=int(window))
            bundle = train_hybrid_bundle(feat_df, feat_cols, test_frac=test_frac, dc_weight=dc_weight)
            st.session_state.setdefault("trained", {})[league] = bundle
            st.session_state["active_league"] = league

        st.success(f"Trained {league} successfully.")
        ok, msg = persist_trained_bundle(league, bundle)
        if ok:
            st.caption(msg)
        else:
            st.warning(msg)

    trained = st.session_state.get("trained", {}).get(league)
    if trained:
        st.dataframe(trained["metrics"], use_container_width=True, hide_index=True)
