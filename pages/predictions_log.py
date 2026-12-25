import html
import streamlit as st
from core.storage import persist_predictions_log


def _esc(val) -> str:
    return html.escape(str(val or ""))


def _inject_log_card_styles():
    st.markdown(
        """
        <style>
        .ma-log-card {
            background: linear-gradient(180deg, rgba(15, 23, 42, 0.96), rgba(15, 23, 42, 0.82));
            border: 1px solid rgba(148, 163, 184, 0.22);
            border-radius: 16px;
            padding: 16px 18px;
            margin-bottom: 12px;
            box-shadow: 0 10px 24px rgba(0, 0, 0, 0.22);
        }
        .ma-log-head {
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            gap: 12px;
            margin-bottom: 12px;
            padding-bottom: 10px;
            border-bottom: 1px solid rgba(148, 163, 184, 0.14);
        }
        .ma-match-title {
            font-size: 1.05rem;
            font-weight: 800;
            color: #f8fafc;
            line-height: 1.3;
        }
        .ma-match-meta {
            font-size: 0.78rem;
            color: #94a3b8;
            margin-top: 3px;
        }
        .ma-badge {
            font-size: 0.72rem;
            font-weight: 700;
            padding: 4px 10px;
            border-radius: 999px;
            white-space: nowrap;
        }
        .ma-badge-pending {
            background: rgba(245, 158, 11, 0.16);
            color: #fbbf24;
            border: 1px solid rgba(245, 158, 11, 0.35);
        }
        .ma-badge-done {
            background: rgba(16, 185, 129, 0.16);
            color: #34d399;
            border: 1px solid rgba(16, 185, 129, 0.35);
        }
        .ma-market-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(135px, 1fr));
            gap: 8px;
        }
        .ma-market-box {
            background: rgba(30, 41, 59, 0.65);
            border: 1px solid rgba(148, 163, 184, 0.14);
            border-radius: 12px;
            padding: 9px 11px;
        }
        .ma-market-label {
            font-size: 0.7rem;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: #94a3b8;
            margin-bottom: 3px;
        }
        .ma-market-val {
            font-size: 0.88rem;
            font-weight: 700;
            color: #e2e8f0;
        }
        .ma-score-pill {
            display: inline-block;
            margin-top: 8px;
            font-size: 0.82rem;
            font-weight: 700;
            color: #cbd5e1;
            background: rgba(51, 65, 85, 0.55);
            padding: 4px 10px;
            border-radius: 8px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_prediction_card(item: dict, idx: int, is_done: bool):
    home = _esc(item.get("home", "Home"))
    away = _esc(item.get("away", "Away"))
    league = _esc(item.get("league", "League"))
    date_str = _esc(item.get("date", ""))

    p_1x2 = _esc(item.get("p_1x2", "—"))
    p_btts = _esc(item.get("p_btts", "—"))
    p_ou25 = _esc(item.get("p_ou25", "—"))
    p_ou35 = _esc(item.get("p_ou35", "—"))
    p_ou45 = _esc(item.get("p_ou45", "—"))

    badge_cls = "ma-badge-done" if is_done else "ma-badge-pending"
    badge_txt = "Done" if is_done else "Pending"

    score_html = ""
    if is_done and item.get("hg") is not None and item.get("ag") is not None:
        score_html = f'<div class="ma-score-pill">Final Score: {int(item["hg"])} - {int(item["ag"])}</div>'

    st.markdown(
        f"""
        <div class="ma-log-card">
          <div class="ma-log-head">
            <div>
              <div class="ma-match-title">{home} vs {away}</div>
              <div class="ma-match-meta">{league} • {date_str}</div>
            </div>
            <span class="ma-badge {badge_cls}">{badge_txt}</span>
          </div>
          <div class="ma-market-grid">
            <div class="ma-market-box">
              <div class="ma-market-label">1X2 (H/D/A)</div>
              <div class="ma-market-val">{p_1x2}</div>
            </div>
            <div class="ma-market-box">
              <div class="ma-market-label">BTTS (Y/N)</div>
              <div class="ma-market-val">{p_btts}</div>
            </div>
            <div class="ma-market-box">
              <div class="ma-market-label">O/U 2.5</div>
              <div class="ma-market-val">{p_ou25}</div>
            </div>
            <div class="ma-market-box">
              <div class="ma-market-label">O/U 3.5</div>
              <div class="ma-market-val">{p_ou35}</div>
            </div>
            <div class="ma-market-box">
              <div class="ma-market-label">O/U 4.5</div>
              <div class="ma-market-val">{p_ou45}</div>
            </div>
          </div>
          {score_html}
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not is_done:
        with st.container(border=True):
            c1, c2, c3 = st.columns([1, 1, 1.6])
            hg = c1.number_input("HG", min_value=0, max_value=20, value=0, step=1, key=f"hg_{idx}")
            ag = c2.number_input("AG", min_value=0, max_value=20, value=0, step=1, key=f"ag_{idx}")
            with c3:
                st.write("")
                if st.button("Save & Move to Done", key=f"save_done_{idx}", use_container_width=True, type="primary"):
                    item["hg"] = int(hg)
                    item["ag"] = int(ag)
                    item["status"] = "done"
                    ok, msg = persist_predictions_log(st.session_state["predictions_log"])
                    if ok:
                        st.toast("Saved & synced to GitHub")
                    else:
                        st.warning(msg)
                    st.rerun()


def render():
    _inject_log_card_styles()
    st.markdown("### 5. Predictions Log")

    logs = st.session_state.setdefault("predictions_log", [])
    leagues_avail = sorted({str(x.get("league", "Unknown")) for x in logs})
    league_filter = st.selectbox("League Filter", ["All"] + leagues_avail)

    filtered = [
        (i, x) for i, x in enumerate(logs)
        if league_filter == "All" or str(x.get("league", "Unknown")) == league_filter
    ]

    pending = [(i, x) for i, x in filtered if x.get("status", "pending") != "done"]
    done = [(i, x) for i, x in filtered if x.get("status", "pending") == "done"]

    tab_pending, tab_done = st.tabs([f"⏳ Pending ({len(pending)})", f"✅ Done ({len(done)})"])

    with tab_pending:
        if not pending:
            st.info("No pending predictions.")
        for i, item in pending:
            _render_prediction_card(item, i, is_done=False)

    with tab_done:
        if not done:
            st.info("No completed predictions yet.")
        for i, item in done:
            _render_prediction_card(item, i, is_done=True)
