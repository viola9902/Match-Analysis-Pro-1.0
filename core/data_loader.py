import re
import numpy as np
import pandas as pd


def _clean_col(name: str) -> str:
    cleaned = str(name).replace("\ufeff", "").strip().lower()
    return re.sub(r"[\s\-]+", "_", cleaned)


def _parse_result_series(series: pd.Series) -> tuple[pd.Series, pd.Series]:
    extracted = (
        series.astype(str)
        .str.strip()
        .str.extract(r"^\s*(\d+)\s*[-–:]\s*(\d+)\s*$")
    )
    hg = pd.to_numeric(extracted[0], errors="coerce")
    ag = pd.to_numeric(extracted[1], errors="coerce")
    return hg, ag


def load_and_normalize_csvs(uploaded_files) -> pd.DataFrame:
    if not uploaded_files:
        raise ValueError("No CSV files provided.")

    frames = []
    for f in uploaded_files:
        if hasattr(f, "seek"):
            f.seek(0)
        df = pd.read_csv(f, sep=None, engine="python")
        cols = {_clean_col(c): c for c in df.columns}

        date_col = (
            cols.get("date")
            or cols.get("match_date")
            or cols.get("fixture_date")
            or cols.get("date_utc")
        )
        home_col = (
            cols.get("home_team")
            or cols.get("home")
            or cols.get("hometeam")
            or cols.get("team_1")
        )
        away_col = (
            cols.get("away_team")
            or cols.get("away")
            or cols.get("awayteam")
            or cols.get("team_2")
        )

        if not all([date_col, home_col, away_col]):
            raise ValueError(
                f"Missing required columns in {getattr(f, 'name', 'CSV')}. "
                f"Found: {list(df.columns)}"
            )

        hg_col = cols.get("hg") or cols.get("fthg") or cols.get("home_goals")
        ag_col = cols.get("ag") or cols.get("ftag") or cols.get("away_goals")
        result_col = cols.get("result") or cols.get("score") or cols.get("ft")

        if hg_col and ag_col:
            hg = pd.to_numeric(df[hg_col], errors="coerce")
            ag = pd.to_numeric(df[ag_col], errors="coerce")
        elif result_col:
            hg, ag = _parse_result_series(df[result_col])
        else:
            hg = pd.Series(np.nan, index=df.index, dtype="float64")
            ag = pd.Series(np.nan, index=df.index, dtype="float64")

        parsed_dates = pd.to_datetime(
            df[date_col],
            format="mixed",
            dayfirst=True,
            errors="coerce",
        )

        norm = pd.DataFrame({
            "Date": parsed_dates,
            "Round": pd.to_numeric(df[cols["round_number"]], errors="coerce") if "round_number" in cols else np.nan,
            "Location": df[cols["location"]].astype(str).str.strip() if "location" in cols else "",
            "Home": df[home_col].astype(str).str.strip(),
            "Away": df[away_col].astype(str).str.strip(),
            "HG": hg,
            "AG": ag,
        })
        frames.append(norm)

    out = (
        pd.concat(frames, ignore_index=True)
        .dropna(subset=["Date", "Home", "Away"])
    )
    out = out[out["Home"] != out["Away"]].sort_values("Date").reset_index(drop=True)
    out["Played"] = out["HG"].notna() & out["AG"].notna()
    return out


def build_features(df: pd.DataFrame, window: int = 5):
    data = df.copy()
    data["Date"] = pd.to_datetime(data["Date"], errors="coerce")
    data = data.sort_values("Date").reset_index(drop=True)
    if "Played" not in data.columns:
        data["Played"] = data["HG"].notna() & data["AG"].notna()

    teams = sorted(set(data["Home"]).union(set(data["Away"])))
    elo = {t: 1500.0 for t in teams}
    hist = {t: [] for t in teams}

    h_elo, a_elo, elo_diff = [], [], []
    h_gf, h_ga, a_gf, a_ga = [], [], [], []
    feat_cols = ["Home_Elo", "Away_Elo", "Elo_Diff", "H_GF_Avg", "H_GA_Avg", "A_GF_Avg", "A_GA_Avg"]

    for row in data.itertuples():
        h, a = row.Home, row.Away
        eh, ea = elo[h], elo[a]
        h_elo.append(eh)
        a_elo.append(ea)
        elo_diff.append(eh - ea)

        hh = hist[h][-window:]
        ah = hist[a][-window:]
        h_gf.append(np.mean([x[0] for x in hh]) if hh else 1.2)
        h_ga.append(np.mean([x[1] for x in hh]) if hh else 1.1)
        a_gf.append(np.mean([x[0] for x in ah]) if ah else 1.0)
        a_ga.append(np.mean([x[1] for x in ah]) if ah else 1.2)

        if row.Played:
            hg, ag = float(row.HG), float(row.AG)
            hist[h].append((hg, ag))
            hist[a].append((ag, hg))
            actual = 1.0 if hg > ag else (0.5 if hg == ag else 0.0)
            exp = 1.0 / (1.0 + 10.0 ** ((ea - eh) / 400.0))
            k = 24.0
            elo[h] = eh + k * (actual - exp)
            elo[a] = ea + k * ((1.0 - actual) - (1.0 - exp))

    data["Home_Elo"] = h_elo
    data["Away_Elo"] = a_elo
    data["Elo_Diff"] = elo_diff
    data["H_GF_Avg"] = h_gf
    data["H_GA_Avg"] = h_ga
    data["A_GF_Avg"] = a_gf
    data["A_GA_Avg"] = a_ga
    data["TotalGoals"] = np.where(data["Played"], data["HG"] + data["AG"], np.nan)
    data["BTTS"] = np.where(data["Played"], ((data["HG"] > 0) & (data["AG"] > 0)).astype(float), np.nan)
    return data, feat_cols
