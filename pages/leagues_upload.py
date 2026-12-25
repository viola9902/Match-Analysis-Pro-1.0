import streamlit as st
from core.data_loader import load_and_normalize_csvs
from core.storage import persist_uploaded_csv, save_bytes_to_github


def render():
    st.markdown("### 1. Leagues & CSV")
    league_name = st.text_input(
        "League Name",
        value=st.session_state.get("active_league", "Egyptian Premier League"),
    )
    crest_file = st.file_uploader("League Crest (PNG/JPG)", type=["png", "jpg", "jpeg"])
    csv_files = st.file_uploader(
        "Season CSV Files (Multi-Select)",
        type=["csv"],
        accept_multiple_files=True,
    )

    if st.button("Save League Dataset", type="primary", use_container_width=True):
        if not csv_files:
            st.error("Please select at least one CSV file.")
            return

        df = load_and_normalize_csvs(csv_files)
        leagues = st.session_state.setdefault("leagues", {})
        crest_bytes = crest_file.getvalue() if crest_file else leagues.get(league_name, {}).get("crest")

        leagues[league_name] = {
            "df": df,
            "crest": crest_bytes,
        }
        st.session_state["active_league"] = league_name
        st.success(f"Saved {league_name} ({len(df)} matches).")

        # حفظ النسخة الموحدة كـ CSV في GitHub لضمان بقائها بعد إعادة التشغيل
        csv_bytes = df.to_csv(index=False).encode("utf-8")
        ok, msg = persist_uploaded_csv(league_name, csv_bytes)
        if ok:
            st.caption(msg)
        else:
            st.warning(msg)

        if crest_file:
            safe_name = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in league_name)
            c_ok, c_msg = save_bytes_to_github(
                f"data/uploads/{safe_name}_crest.png",
                crest_file.getvalue(),
                f"chore: upload crest for {league_name}",
            )
            if not c_ok:
                st.warning(c_msg)

    leagues = st.session_state.get("leagues", {})
    if leagues:
        st.markdown("#### Saved Leagues")
        for name, info in leagues.items():
            st.markdown(f"- **{name}**: `{len(info['df'])}` matches")
