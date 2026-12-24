import streamlit as st
from core.accumulator import calc_slip_success_rate
from core.evaluator import sync_accumulator_with_predictions

def render():
    st.markdown("### 6. Accumulator Log")
    acc_logs = st.session_state.get("accumulator_log", [])
    preds_log = st.session_state.get("predictions_log", [])

    if not acc_logs:
        st.info("No accumulators created yet.")
        return

    for idx, raw_slip in enumerate(acc_logs):
        slip = sync_accumulator_with_predictions(raw_slip, preds_log)
        acc_logs[idx] = slip
        pred_rate, total_odd = calc_slip_success_rate(slip["legs"])
        actual_txt = f"{slip['actual_hit_rate']*100:.1f}%" if slip["actual_hit_rate"] is not None else "Pending"

        with st.expander(
            f"Slip #{slip['id']} • {slip['status']} • Predicted: {pred_rate*100:.2f}% • "
            f"Actual Hit: {actual_txt} ({slip['hits']}/{len(slip['legs'])}) • Odd: {total_odd:.2f}",
            expanded=(idx == 0),
        ):
            for leg in slip["legs"]:
                icon = {"Won": "✅", "Lost": "❌", "Pending": "⏳"}.get(leg.get("result", "Pending"), "⏳")
                st.markdown(
                    f"{icon} **{leg['Match']}** — `{leg['Market']}`: **{leg['Selection']}** "
                    f"| Prob: **`{leg['Prob']*100:.1f}%`** | Odd: `{leg['Odd']:.2f}` | FT: `{leg.get('actual_ft', '-')}`"
                )
