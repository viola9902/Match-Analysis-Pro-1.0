import streamlit as st
from core.data_loader import load_and_normalize_csvs

def render():
    st.markdown("### 1. Leagues & CSV")
    league_name = st.text_input("League Name", value=st.session_state.get("active_league", "Egyptian Premier League"))
    crest_file = st.file_uploader("League Crest (PNG/JPG)", type=["png", "jpg", "jpeg"])
    csv_files = st.file_uploader("Season CSV Files (Multi-Select)", type=["csv"], accept_multiple_files=True)

    if st.button("Save League Dataset", type="primary", use_container_width=True):
        if not csv_files:
            st.error("Please select at least one CSV file.")
            return
        df = load_and_normalize_csvs(csv_files)
        leagues = st.session_state.setdefault("leagues", {})
        leagues[league_name] = {
            "df": df,
            "crest": crest_file.getvalue() if crest_file else leagues.get(league_name, {}).get("crest"),
        }
        st.session_state["active_league"] = league_name
        st.success(f"Saved {league_name} ({len(df)} matches).")

    leagues = st.session_state.get("leagues", {})
    if leagues:
        st.markdown("#### Saved Leagues")
        for name, info in leagues.items():
            st.markdown(f"- **{name}**: `{len(info['df'])}` matches")
