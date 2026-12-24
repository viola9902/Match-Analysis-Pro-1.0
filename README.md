# Match Analysis Pro 2027

Modular Streamlit football match prediction & tracking application with:
- Collapsible left navigation sidebar (`⫶☰` toggle + native Streamlit sidebar collapse)
- Multi-season CSV ingestion & league crests
- Dixon-Coles + XGBoost hybrid modeling with time-based Log-Loss evaluation
- Manual odds entry, De-vig, Edge, EV, Fair Odd, and `+ Slip`
- Accumulator Slip builder (from `Predicted Matches` only, max 5 legs)
- `Predictions Log` with `Pending` and `Done` tabs + actual score (`HG`, `AG`) evaluation
- `Accumulator Log` synced with `Predictions Log` actual results
- `Prediction Analysis` by market, league, and `League × Market` matrix

## Run
```bash
pip install -r requirements.txt
streamlit run app.py
```
