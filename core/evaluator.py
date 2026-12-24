import pandas as pd

MARKET_SPECS = {
    "1X2": [("1X2_H", "Home (1)"), ("1X2_D", "Draw (X)"), ("1X2_A", "Away (2)")],
    "BTTS": [("BTTS_Y", "BTTS Yes"), ("BTTS_N", "BTTS No")],
    "O/U 2.5": [("O25_O", "Over 2.5"), ("O25_U", "Under 2.5")],
    "O/U 3.5": [("O35_O", "Over 3.5"), ("O35_U", "Under 3.5")],
    "O/U 4.5": [("O45_O", "Over 4.5"), ("O45_U", "Under 4.5")],
}

def evaluate_actual_markets(hg: int, ag: int) -> dict:
    total = int(hg) + int(ag)
    if hg > ag:
        res_1x2 = ("1X2_H", "Home (1)")
    elif hg == ag:
        res_1x2 = ("1X2_D", "Draw (X)")
    else:
        res_1x2 = ("1X2_A", "Away (2)")
    btts_yes = (hg > 0) and (ag > 0)
    return {
        "1X2": res_1x2,
        "BTTS": ("BTTS_Y", "BTTS Yes") if btts_yes else ("BTTS_N", "BTTS No"),
        "O/U 2.5": ("O25_O", "Over 2.5") if total >= 3 else ("O25_U", "Under 2.5"),
        "O/U 3.5": ("O35_O", "Over 3.5") if total >= 4 else ("O35_U", "Under 3.5"),
        "O/U 4.5": ("O45_O", "Over 4.5") if total >= 5 else ("O45_U", "Under 4.5"),
    }

def selection_to_key(selection: str) -> str:
    s = selection.lower()
    if "home" in s or "(1)" in s: return "1X2_H"
    if "draw" in s or "(x)" in s: return "1X2_D"
    if "away" in s or "(2)" in s: return "1X2_A"
    if "btts yes" in s: return "BTTS_Y"
    if "btts no" in s: return "BTTS_N"
    if "over 2.5" in s: return "O25_O"
    if "under 2.5" in s: return "O25_U"
    if "over 3.5" in s: return "O35_O"
    if "under 3.5" in s: return "O35_U"
    if "over 4.5" in s: return "O45_O"
    return "O45_U"

def attach_actual_result(record: dict, hg: int, ag: int) -> dict:
    hg, ag = int(hg), int(ag)
    actual_map = evaluate_actual_markets(hg, ag)
    probs = record["probs"]
    market_hits = {}
    hits_count = 0

    for market, specs in MARKET_SPECS.items():
        actual_key, actual_label = actual_map[market]
        pred_key, pred_label = max(specs, key=lambda s: float(probs.get(s[0], 0.0)))
        pred_prob = float(probs.get(pred_key, 0.0))
        actual_prob = float(probs.get(actual_key, 0.0))
        hit = (pred_key == actual_key)
        if hit:
            hits_count += 1
        market_hits[market] = {
            "predicted_key": pred_key,
            "predicted_label": pred_label,
            "predicted_prob": pred_prob,
            "actual_key": actual_key,
            "actual_label": actual_label,
            "actual_prob": actual_prob,
            "top_pick_hit": hit,
            "brier": (actual_prob - 1.0) ** 2,
        }

    record["status"] = "Done"
    record["actual_score"] = {"hg": hg, "ag": ag}
    record["market_hits"] = market_hits
    record["match_hit_rate"] = hits_count / len(MARKET_SPECS)
    record["match_hits_count"] = hits_count
    return record

def sync_accumulator_with_predictions(slip: dict, predictions_log: list) -> dict:
    by_id = {r["match_id"]: r for r in predictions_log}
    resolved_legs = []
    hits = 0
    resolved_count = 0

    for leg in slip["legs"]:
        rec = by_id.get(leg["match_id"])
        leg_copy = dict(leg)
        if rec and rec.get("status") == "Done" and rec.get("actual_score"):
            hg = rec["actual_score"]["hg"]
            ag = rec["actual_score"]["ag"]
            actual_map = evaluate_actual_markets(hg, ag)
            win_key, _ = actual_map[leg["Market"]]
            won = (selection_to_key(leg["Selection"]) == win_key)
            leg_copy["result"] = "Won" if won else "Lost"
            leg_copy["actual_ft"] = f"{hg}-{ag}"
            resolved_count += 1
            if won:
                hits += 1
        else:
            leg_copy["result"] = "Pending"
            leg_copy["actual_ft"] = "-"
        resolved_legs.append(leg_copy)

    total_legs = len(resolved_legs)
    if resolved_count == 0:
        slip_status, actual_rate = "Pending", None
    elif hits == total_legs:
        slip_status, actual_rate = "Won", 1.0
    elif resolved_count == total_legs and hits < total_legs:
        slip_status, actual_rate = "Lost", hits / total_legs
    else:
        slip_status, actual_rate = "Partial", hits / resolved_count

    return {
        **slip,
        "legs": resolved_legs,
        "status": slip_status,
        "hits": hits,
        "resolved_count": resolved_count,
        "actual_hit_rate": actual_rate,
    }

def build_analysis_tables(predictions_log: list):
    rows = []
    for rec in predictions_log:
        if rec.get("status") != "Done" or not rec.get("market_hits"):
            continue
        for mkt, info in rec["market_hits"].items():
            rows.append({
                "League": rec["League"],
                "Market": mkt,
                "Hit": 1 if info["top_pick_hit"] else 0,
                "Brier": info.get("brier", 0.0),
            })
    if not rows:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    df = pd.DataFrame(rows)
    by_market = (
        df.groupby("Market", as_index=False)
        .agg(Matches=("Hit", "count"), Wins=("Hit", "sum"), Success_Rate=("Hit", "mean"), Brier=("Brier", "mean"))
        .sort_values("Success_Rate", ascending=False)
    )
    by_league = (
        df.groupby("League", as_index=False)
        .agg(Matches=("Hit", "count"), Wins=("Hit", "sum"), Success_Rate=("Hit", "mean"))
        .sort_values("Success_Rate", ascending=False)
    )
    matrix = df.pivot_table(index="League", columns="Market", values="Hit", aggfunc="mean")
    return by_market, by_league, matrix
