import numpy as np
import pandas as pd

def devig_probs(odds_list):
    implied = np.array([1.0 / o for o in odds_list if o and o > 1.0], dtype=float)
    s = implied.sum()
    return implied / s if s > 0 else implied

def evaluate_pick(match_id, league, match_date, home, away, market, selection, model_prob, odd, fair_market_prob=None):
    odd = float(odd)
    implied = (1.0 / odd) if odd > 1.0 else 0.0
    ref_prob = fair_market_prob if fair_market_prob is not None else implied
    edge = (model_prob - ref_prob) * 100.0
    ev = (model_prob * odd - 1.0) * 100.0
    fair_odd = (1.0 / model_prob) if model_prob > 0 else np.nan
    score = (model_prob * 60.0) + max(edge, -10.0) * 1.5 + max(ev, -15.0) * 0.6
    return {
        "match_id": match_id,
        "League": league,
        "Date": match_date,
        "Match": f"{home} vs {away}",
        "Market": market,
        "Selection": selection,
        "Prob": float(model_prob),
        "Odd": odd,
        "Fair Odd": float(fair_odd),
        "Edge %": float(edge),
        "EV %": float(ev),
        "Score": float(score),
    }

def record_match_prediction(match_id, league, match_date, home, away, xg, probs_dict, odds_dict=None):
    return {
        "match_id": match_id,
        "League": league,
        "Date": match_date,
        "Home": home,
        "Away": away,
        "Match": f"{home} vs {away}",
        "Home_xG": float(xg[0]),
        "Away_xG": float(xg[1]),
        "status": "Pending",
        "probs": {
            "1X2_H": float(probs_dict["1x2"][0]),
            "1X2_D": float(probs_dict["1x2"][1]),
            "1X2_A": float(probs_dict["1x2"][2]),
            "BTTS_Y": float(probs_dict["btts"][1]),
            "BTTS_N": float(probs_dict["btts"][0]),
            "O25_O": float(probs_dict["o25"][1]),
            "O25_U": float(probs_dict["o25"][0]),
            "O35_O": float(probs_dict["o35"][1]),
            "O35_U": float(probs_dict["o35"][0]),
            "O45_O": float(probs_dict["o45"][1]),
            "O45_U": float(probs_dict["o45"][0]),
        },
        "odds": odds_dict or {},
    }

def best_picks_from_predictions(predictions_log, max_legs=5, allowed_markets=None, market_logloss=None):
    if not predictions_log:
        return []

    market_map = [
        ("1X2", "Home (1)", "1X2_H", "home"),
        ("1X2", "Draw (X)", "1X2_D", "draw"),
        ("1X2", "Away (2)", "1X2_A", "away"),
        ("BTTS", "BTTS Yes", "BTTS_Y", "btts_y"),
        ("BTTS", "BTTS No", "BTTS_N", "btts_n"),
        ("O/U 2.5", "Over 2.5", "O25_O", "o25"),
        ("O/U 2.5", "Under 2.5", "O25_U", "u25"),
        ("O/U 3.5", "Over 3.5", "O35_O", "o35"),
        ("O/U 3.5", "Under 3.5", "O35_U", "u35"),
        ("O/U 4.5", "Over 4.5", "O45_O", "o45"),
        ("O/U 4.5", "Under 4.5", "O45_U", "u45"),
    ]

    best_per_match = []
    for rec in predictions_log:
        probs = rec["probs"]
        odds = rec.get("odds", {})
        candidates = []
        for market, label, p_key, o_key in market_map:
            if allowed_markets and market not in allowed_markets:
                continue
            prob = float(probs.get(p_key, 0.0))
            odd = float(odds.get(o_key, 0.0)) if odds.get(o_key, 0.0) > 1.0 else None
            edge = ((prob - (1.0 / odd)) * 100.0) if odd else 0.0
            ll = (market_logloss or {}).get(market, 0.70)
            ll_bonus = max(0.0, (1.0 - ll)) * 12.0
            score = prob * 100.0 + (max(edge, -10.0) * 1.1 if odd else 0.0) + ll_bonus
            candidates.append({
                "match_id": rec["match_id"],
                "League": rec["League"],
                "Date": rec["Date"],
                "Match": rec["Match"],
                "Market": market,
                "Selection": label,
                "Prob": prob,
                "Odd": odd if odd else round(1.0 / max(prob, 0.01), 2),
                "Has_Manual_Odd": odd is not None,
                "Edge %": edge,
                "Score": score,
            })
        if candidates:
            best_per_match.append(max(candidates, key=lambda x: x["Score"]))

    best_per_match.sort(key=lambda x: x["Score"], reverse=True)
    return best_per_match[:max_legs]

def calc_slip_success_rate(legs):
    if not legs:
        return 0.0, 1.0
    probs = [float(x["Prob"]) for x in legs]
    odds = [float(x["Odd"]) for x in legs]
    return float(np.prod(probs)), float(np.prod(odds))
