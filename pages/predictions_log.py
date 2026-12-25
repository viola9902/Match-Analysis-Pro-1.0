import html
import re
import streamlit as st

try:
    from core.storage import persist_predictions_log
except Exception:
    persist_predictions_log = None


def _esc(val) -> str:
    return html.escape(str(val or ""))


def _split_parts(val, expected_len: int) -> list[str]:
    if isinstance(val, (list, tuple)):
        parts = [
            f"{float(x) * 100:.0f}%" if isinstance(x, (int, float)) and float(x) <= 1.0 else str(x)
            for x in val
        ]
    elif isinstance(val, dict):
        parts = [
            f"{float(v) * 100:.0f}%" if isinstance(v, (int, float)) and float(v) <= 1.0 else str(v)
            for v in val.values()
        ]
    else:
        text = str(val or "").strip()
        if not text or text == "—":
            parts = []
        else:
            parts = [p.strip() for p in re.split(r"[/|,-]", text) if p.strip()]

    while len(parts) < expected_len:
        parts.append("—")
    return parts[:expected_len]


def _check_market_hit(market: str, val, hg: int, ag: int) -> bool | None:
    parts = _split_parts(val, 3 if market == "1X2" else 2)
    nums = []
    for p in parts:
        m = re.search(r"(\d+(?:\.\d+)?)", p)
        nums.append(float(m.group(1)) if m else -1.0)
    if max(nums) < 0:
        return None

    best_idx = int(max(range(len(nums)), key=lambda i: nums[i]))
    total_goals = hg + ag

    if market == "1X2":
        actual = 0 if hg > ag else (1 if hg == ag else 2)
        return best_idx == actual
    if market == "BTTS":
        actual = 0 if (hg > 0 and ag > 0) else 1
        return best_idx == actual
    if market == "O/U 2.5":
        actual = 0 if total_goals > 2.5 else 1
        return best_idx == actual
    if market == "O/U 3.5":
        actual = 0 if total_goals > 3.5 else 1
        return best_idx == actual
    if market == "O/U 4.5":
        actual = 0 if total_goals > 4.5 else 1
        return best_idx == actual
    return None


def _inject_styles():
    st.markdown(
        """
        <style>
        .ma-card {
            background: linear-gradient(180deg, rgba(15, 23, 42, 0.96), rgba(15, 23, 42, 0.84));
            border: 1px solid rgba(148, 163, 184, 0.22);
            border-radius: 16px;
            padding: 14px;
            margin-bottom: 12px;
            box-shadow: 0 10px 24px rgba(0, 0, 0, 0.24);
        }
        .ma-meta-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
            gap: 8px;
            margin-bottom: 12px;
        }
        .ma-meta-box {
            background: rgba(30, 41, 59, 0.65);
            border: 1px solid rgba(148, 163, 184, 0.16);
            border-radius: 10px;
            padding: 8px 10px;
        }
        .ma-meta-lbl {
            font-size: 0.68rem;
            color: #94a3b8;
            margin-bottom: 2px;
        }
        .ma-meta-val {
            font-size: 0.86rem;
            font-weight: 700;
            color: #f8fafc;
            word-break: break-word;
        }
        .ma-markets-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(165px, 1fr));
            gap: 10px;
        }
        .ma-mkt-card {
            background: rgba(2, 6, 23, 0.68);
            border: 1px solid rgba(148, 163, 184, 0.18);
            border-radius: 12px;
            padding: 10px;
        }
        .ma-mkt-head {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 8px;
            font-size: 0.78rem;
            font-weight: 800;
            color: #cbd5e1;
        }
        .ma-pill {
            font-size: 0.68rem;
            padding: 2px 7px;
            border-radius: 999px;
            font-weight: 700;
        }
        .ma-pill-pending {
            background: rgba(245, 158, 11, 0.16);
            color: #fbbf24;
            border: 1px solid rgba(245, 158, 11, 0.35);
        }
        .ma-pill-done {
            background: rgba(16, 185, 129, 0.16);
            color: #34d399;
            border: 1px solid rgba(16, 185, 129, 0.35);
        }
        .ma-pill-hit {
            background: rgba(16, 185, 129, 0.18);
            color: #34d399;
        }
        .ma-pill-miss {
            background: rgba(239, 68, 68, 0.18);
            color: #f87171;
        }
        .ma-splits {
            display: grid;
            gap: 6px;
        }
        .ma-splits-3 {
            grid-template-columns: repeat(3, 1fr);
        }
        .ma-splits-2 {
            grid-template-columns: repeat(2, 1fr);
        }
        .ma-split-cell {
            background: rgba(30, 41, 59, 0.55);
            border-radius: 8px;
            padding: 6px 4px;
            text-align: center;
        }
        .ma-split-k {
            font-size: 0.66rem;
            color: #94a3b8;
        }
        .ma-split-v {
            font-size: 0.86rem;
            font-weight: 700;
            color: #f8fafc;
        }
        .ma-score-bar {
            margin-top: 10px;
            padding: 7px 11px;
            border-radius: 10px;
            background: rgba(51, 65, 85, 0.45);
            font-size: 0.84rem;
            font-weight: 700;
            color: #e2e8f0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _market_card_html(title: str, labels: list[str], raw_val, is_done: bool, hg: int | None, ag: int | None) -> str:
    parts = _split_parts(raw_val, len(labels))
    grid_cls = "ma-splits-3" if len(labels) == 3 else "ma-splits-2"

    hit_html = ""
    if is_done and hg is not None and ag is not None:
        res = _check_market_hit(title, raw_val, hg, ag)
        if res is True:
            hit_html = '<span class="ma-pill ma-pill-hit">Hit</span>'
        elif res is False:
            hit_html = '<span class="ma-pill ma-pill-miss">Miss</span>'

    cells = "".join(
        f'<div class="ma-split-cell"><div class="ma-split-k">{_esc(lbl)}</div><div class="ma-split-v">{_esc(val)}</div></div>'
        for lbl, val in zip(labels, parts)
    )

    return (
        f'<div class="ma-mkt-card">'
        f'<div class="ma-mkt-head"><span>{_esc(title)}</span>{hit_html}</div>'
        f'<div class="ma-splits {grid_cls}">{cells}</div>'
        f"</div>"
    )


def _render_card(item: dict, idx: int, is_done: bool):
    league = _esc(item.get("league", "Unknown"))
    home = _esc(item.get("home", "Home"))
    away = _esc(item.get("away", "Away"))
    date_str = _esc(item.get("date", "—"))

    hg = item.get("hg")
    ag = item.get("ag")
    hg_int = int(hg) if hg is not None else None
    ag_int = int(ag) if ag is not None else None

    status_cls = "ma-pill-done" if is_done else "ma-pill-pending"
    status_txt = "Done" if is_done else "Pending"

    market_cards = "".join(
        [
            _market_card_html("1X2", ["H", "D", "A"], item.get("p_1x2"), is_done, hg_int, ag_int),
            _market_card_html("BTTS", ["Yes", "No"], item.get("p_btts"), is_done, hg_int, ag_int),
            _market_card_html("O/U 2.5", ["Over", "Under"], item.get("p_ou25"), is_done, hg_int, ag_int),
            _market_card_html("O/U 3.5", ["Over", "Under"], item.get("p_ou35"), is_done, hg_int, ag_int),
            _market_card_html("O/U 4.5", ["Over", "Under"], item.get("p_ou45"), is_done, hg_int, ag_int),

        ]
    )

    score_html = ""
    if is_done and hg_int is not None and ag_int is not None:
        score_html = f'<div class="ma-score-bar">Final Score: {hg_int} - {ag_int}</div>'

    st.markdown(
        f"""
        <div class="ma-card">
          <div class="ma-meta-grid">
            <div class="ma-meta-box"><div class="ma-meta-lbl">League</div><div class="ma-meta-val">{league}</div></div>
            <div class="ma-meta-box"><div class="ma-meta-lbl">Home</div><div class="ma-meta-val">{home}</div></div>
            <div class="ma-meta-box"><div class="ma-meta-lbl">Away</div><div class="ma-meta-val">{away}</div></div>
            <div class="ma-meta-box"><div class="ma-meta-lbl">Date</div><div class="ma-meta-val">{date_str}</div></div>
            <div class="ma-meta-box">
              <div class="ma-meta-lbl">Status</div>
              <div class="ma-meta-val"><span class="ma-pill {status_cls}">{status_txt}</span></div>
            </div>
          </div>
          <div class="ma-markets-grid">{market_cards}</div>
          {score_html}
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not is_done:
        with st.container(border=True):
            c1, c2, c3 = st.columns([1, 1, 1.7])
            hg_in = c1.number_input("HG", min_value=0, max_value=20, value=0, step=1, key=f"log_hg_{idx}")
            ag_in = c2.number_input("AG", min_value=0, max_value=20, value=0, step=1, key=f"log_ag_{idx}")
            with c3:
                st.write("")
                if st.button("Save & Move to Done", key=f"log_save_{idx}", type="primary", use_container_width=True):
                    item["hg"] = int(hg_in)
                    item["ag"] = int(ag_in)
                    item["status"] = "done"
                    if callable(persist_predictions_log):
                        ok, msg = persist_predictions_log(st.session_state["predictions_log"])
                        if ok:
                            st.toast("Saved & synced to GitHub")
                        else:
                            st.warning(msg)
                    st.rerun()


def render():
    _inject_styles()
    st.markdown("### 5. Predictions Log")

    logs = st.session_state.setdefault("predictions_log", [])
    leagues_avail = sorted({str(x.get("league", "Unknown")) for x in logs})
    league_filter = st.selectbox("League Filter", ["All"] + leagues_avail, key="log_league_filter")

    filtered = [
        (i, x)
        for i, x in enumerate(logs)
        if league_filter == "All" or str(x.get("league", "Unknown")) == league_filter
    ]

    pending = [(i, x) for i, x in filtered if x.get("status", "pending") != "done"]
    done = [(i, x) for i, x in filtered if x.get("status", "pending") == "done"]

    tab_pending, tab_done = st.tabs([f"⏳ Pending ({len(pending)})", f"✅ Done ({len(done)})"])

    with tab_pending:
        if not pending:
            st.info("No pending predictions.")
        for i, item in pending:
            _render_card(item, i, is_done=False)

    with tab_done:
        if not done:
            st.info("No completed predictions yet.")
        for i, item in done:
            _render_card(item, i, is_done=True)
