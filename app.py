import base64
import html
import io
from pathlib import Path
import streamlit as st
from core.data_loader import load_and_normalize_csvs
from core.storage import restore_state_from_github
from pages import (
    leagues_upload,
    training_logloss,
    match_predictor,
    accumulator_slip,
    predictions_log,
    accumulator_log,
    prediction_analysis,
)

st.session_state.setdefault("sidebar_open", True)
st.session_state.setdefault("active_page", "3. Match Predictor")
st.session_state.setdefault("leagues", {})
st.session_state.setdefault("trained", {})
st.session_state.setdefault("_github_restored", False)

st.set_page_config(
    page_title="Match Analysis Pro 2027",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="expanded" if st.session_state["sidebar_open"] else "collapsed",
)

ASSETS = Path("assets")
st.markdown(f"<style>{(ASSETS / 'css/theme_2027.css').read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

if not st.session_state["sidebar_open"]:
    st.markdown("<style>[data-testid='stSidebar']{display:none !important;}</style>", unsafe_allow_html=True)


def _load_csv_bytes(raw_bytes: bytes, filename: str):
    bio = io.BytesIO(raw_bytes)
    bio.name = filename
    return load_and_normalize_csvs([bio])


if not st.session_state["_github_restored"]:
    restore_state_from_github(_load_csv_bytes)
    st.session_state["_github_restored"] = True

PAGES = [
    ("1. Leagues & CSV", leagues_upload.render),
    ("2. Training & Log-Loss", training_logloss.render),
    ("3. Match Predictor", match_predictor.render),
    ("4. Accumulator Slip", accumulator_slip.render),
    ("5. Predictions Log", predictions_log.render),
    ("6. Accumulator Log", accumulator_log.render),
    ("7. Prediction Analysis", prediction_analysis.render),
]
PAGE_MAP = dict(PAGES)

league = st.session_state.get("active_league", "Egyptian Premier League")
crest_bytes = st.session_state.get("leagues", {}).get(league, {}).get("crest")
crest_img = (
    f'<img src="data:image/png;base64,{base64.b64encode(crest_bytes).decode()}" '
    f'style="width:36px;height:36px;border-radius:10px;object-fit:cover;" />'
    if crest_bytes else '<div class="ma-pill-2027">2027</div>'
)

active_page_label = html.escape(str(st.session_state["active_page"]))
league_label = html.escape(str(league))

top_l, top_r = st.columns([8.6, 1.2])
with top_l:
    st.markdown(
        f'''
        <div class="ma-topbar">
          <div style="display:flex;align-items:center;gap:12px;">
            {crest_img}
            <div>
              <div style="font-weight:800;font-size:1rem;">MATCH ANALYSIS PRO <span class="ma-pill-2027">2027</span></div>
              <div style="font-size:0.78rem;color:#94a3b8;">{league_label} • Dixon-Coles + XGBoost</div>
            </div>
          </div>
          <div style="font-size:0.8rem;color:#cbd5e1;">{active_page_label}</div>
        </div>
        ''',
        unsafe_allow_html=True,
    )
with top_r:
    if st.button("⫶☰", key="toggle_sidebar_btn", help="Toggle Navigation", use_container_width=True):
        st.session_state["sidebar_open"] = not st.session_state["sidebar_open"]
        st.rerun()

with st.sidebar:
    st.markdown("### 2027 Navigation")
    names = [p[0] for p in PAGES]
    current_idx = names.index(st.session_state["active_page"]) if st.session_state["active_page"] in names else 2
    picked = st.radio("Pages", names, index=current_idx, label_visibility="collapsed")
    st.session_state["active_page"] = picked
    st.divider()
    preds_n = len(st.session_state.get("predictions_log", []))
    slips_n = len(st.session_state.get("accumulator_log", []))
    st.markdown(f"- Predictions: **{preds_n}**\n- Accumulators: **{slips_n}**")

PAGE_MAP[st.session_state["active_page"]]()
