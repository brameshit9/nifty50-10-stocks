# Nifty50 Market Pulse — Weighted Breadth Tracker

Streamlit app version of the weighted-breadth Colab script. Pulls live prices
for 48 Nifty50 constituents (weighted by approximate index influence), computes
a bull/bear breadth score, checks NIFTYBEES ETF direction, attempts a NIFTY
options PCR (usually unavailable via yfinance — see note below), and flags a
market signal plus a 75%-breadth "major movers" table.

## ⚠️ Notes before you deploy

- **NIFTY options data**: Yahoo Finance does not reliably expose an NSE/NIFTY
  index options chain via `yfinance` (unlike `^SPX`). `^NSEI` will almost
  always return no expirations, so the "Options" section will usually show
  "unavailable" — this matches the original script's behavior, not a bug.
- **Speed**: the original script made one `yf.download()` call per ticker
  (48 sequential network calls). This version batches them into a single
  `yf.download(list_of_tickers, ...)` call, which is significantly faster and
  less likely to hit rate limits on Streamlit Cloud.
- **Rate limits**: Yahoo Finance occasionally rate-limits cloud IPs too. If you
  see repeated failures, wait a minute and hit "Refresh now", or run locally.
- This app is descriptive market data, not investment advice.

## Step 1 — Push to GitHub

```bash
cd nifty50-market-pulse
git init
git add .
git commit -m "Initial commit: Nifty50 market pulse tracker"
git branch -M main
git remote add origin https://github.com/<your-username>/nifty50-market-pulse.git
git push -u origin main
```

Make sure `app.py` and `requirements.txt` both end up at the **root** of the repo (not nested in a subfolder) — Streamlit Cloud looks for the exact filename `requirements.txt` next to your main file.

## Step 2 — Deploy on Streamlit Community Cloud

1. Go to https://share.streamlit.io and sign in with GitHub.
2. Click **"New app"**.
3. Select:
   - **Repository**: `<your-username>/nifty50-market-pulse`
   - **Branch**: `main`
   - **Main file path**: `app.py`
4. Click **"Deploy"**.

Every `git push` to `main` auto-redeploys. If you add/change `requirements.txt` after the first deploy, go to **Manage app → Reboot app** to force a clean dependency reinstall.

## Step 3 — Run locally instead

```bash
git clone https://github.com/<your-username>/nifty50-market-pulse.git
cd nifty50-market-pulse
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Opens at `http://localhost:8501`.

## Using the app

- **Sidebar**: manual refresh button, or an auto-refresh-every-60s toggle (mirrors the original `while True: ... time.sleep(60)` loop, but Streamlit-friendly via `st.rerun()`).
- **Main panel**: NIFTY index + NIFTYBEES metrics, options PCR (if available), weighted breadth score with a progress bar, the market signal, and the 75%-threshold major-movers table (or the full ranked stock list if neither side has crossed 75%).
