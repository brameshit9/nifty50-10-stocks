"""
Nifty50 Market Pulse — weighted breadth tracker (Streamlit app)
==================================================================
Converted from a Colab script that loops yfinance calls every 60s.

Computes a weighted bull/bear breadth score across 48 Nifty50 constituents,
NIFTY index level, NIFTYBEES ETF, and (best-effort) NIFTY options PCR,
then flags a market signal and a 75%-breadth "major movers" table.

NOTE on NIFTY options data: Yahoo Finance does not reliably expose an
NSE/NIFTY index options chain via yfinance (unlike ^SPX). ^NSEI almost
always returns no `.options`, so that section will usually show
"unavailable" — this mirrors the original script's behavior, not a bug.
For real NIFTY option-chain data you'd need a dedicated NSE data source.
"""

import time
from datetime import datetime

import pandas as pd
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="Nifty50 Market Pulse", layout="wide")

# -------------------------------------------------------------------
# ✅ NIFTY 50 STOCKS WITH WEIGHTS (approximate, free-float index weightage)
# -------------------------------------------------------------------
STOCKS_WEIGHTS = {
    "HDFCBANK.NS": 11, "ICICIBANK.NS": 8, "RELIANCE.NS": 8, "BHARTIARTL.NS": 6,
    "LT.NS": 3, "SBIN.NS": 5, "INFY.NS": 5, "AXISBANK.NS": 2,
    "KOTAKBANK.NS": 2, "M&M.NS": 2, "TCS.NS": 4, "BAJFINANCE.NS": 3,
    "HINDUNILVR.NS": 3, "SUNPHARMA.NS": 2, "MARUTI.NS": 2, "ITC.NS": 2,
    "TITAN.NS": 2, "ULTRACEMCO.NS": 2, "NTPC.NS": 2, "ADANIPORTS.NS": 2,
    "JSWSTEEL.NS": 2, "BEL.NS": 2, "ADANIENT.NS": 1, "BAJAJFINSV.NS": 1,
    "ASIANPAINT.NS": 1, "TATACONSUM.NS": 1, "GRASIM.NS": 1, "HCLTECH.NS": 1,
    "TECHM.NS": 1, "WIPRO.NS": 1, "ONGC.NS": 1, "POWERGRID.NS": 1,
    "COALINDIA.NS": 1, "TATASTEEL.NS": 1, "HINDALCO.NS": 1, "DRREDDY.NS": 1,
    "CIPLA.NS": 1, "EICHERMOT.NS": 1, "BAJAJ-AUTO.NS": 1, "NESTLEIND.NS": 1,
    "APOLLOHOSP.NS": 1, "HDFCLIFE.NS": 1, "SBILIFE.NS": 1, "INDIGO.NS": 1,
    "TRENT.NS": 1, "SHRIRAMFIN.NS": 1, "JIOFIN.NS": 1, "MAXHEALTH.NS": 1,
}
TOTAL_WEIGHT = sum(STOCKS_WEIGHTS.values())
THRESHOLD = 75.0


# -------------------------------------------------------------------
# Data fetch helpers
# -------------------------------------------------------------------
def get_nifty_options_data(nifty_price):
    """Best-effort NIFTY ATM strike + options volume. Usually unavailable via yfinance."""
    try:
        nifty = yf.Ticker("^NSEI")
        expirations = nifty.options
        if not expirations:
            return None, None, None, None, None, None

        nearest_expiry = expirations[0]
        chain = nifty.option_chain(nearest_expiry)
        calls, puts = chain.calls, chain.puts

        all_strikes = calls["strike"].values
        atm_strike = all_strikes[abs(all_strikes - nifty_price).argmin()]

        call_row = calls[calls["strike"] == atm_strike]
        put_row = puts[puts["strike"] == atm_strike]
        call_vol = int(call_row["volume"].values[0]) if not call_row.empty else 0
        put_vol = int(put_row["volume"].values[0]) if not put_row.empty else 0
        total_vol = call_vol + put_vol
        pcr = round(put_vol / call_vol, 2) if call_vol > 0 else float("inf")

        return nearest_expiry, atm_strike, total_vol, pcr, call_vol, put_vol
    except Exception:
        return None, None, None, None, None, None


@st.cache_data(ttl=55, show_spinner=False)
def fetch_batch(tickers: tuple) -> dict:
    """Single batched yfinance call instead of one request per ticker (much faster
    on Streamlit Cloud, where 48 sequential requests can be slow/rate-limited)."""
    data = yf.download(
        list(tickers), period="1d", interval="5m", group_by="ticker",
        progress=False, threads=True,
    )
    return data


def check_market_direction():
    bullish_score = 0
    bearish_score = 0
    bull_stocks, bear_stocks, flat_stocks = [], [], []

    tickers = tuple(STOCKS_WEIGHTS.keys())
    batch = fetch_batch(tickers)

    for ticker, weight in STOCKS_WEIGHTS.items():
        try:
            if isinstance(batch.columns, pd.MultiIndex):
                closes = batch[ticker]["Close"].dropna()
            else:
                closes = batch["Close"].dropna()
            if len(closes) < 2:
                continue
            prev_close = float(closes.iloc[-2])
            current_price = float(closes.iloc[-1])
            chg_pct = ((current_price - prev_close) / prev_close) * 100

            if current_price > prev_close:
                bullish_score += weight
                bull_stocks.append((ticker, weight, chg_pct, current_price))
            elif current_price < prev_close:
                bearish_score += weight
                bear_stocks.append((ticker, weight, chg_pct, current_price))
            else:
                flat_stocks.append((ticker, weight, chg_pct, current_price))
        except Exception:
            continue

    bull_pct = (bullish_score / TOTAL_WEIGHT) * 100
    bear_pct = (bearish_score / TOTAL_WEIGHT) * 100
    bull_stocks.sort(key=lambda x: (-x[1], -x[2]))
    bear_stocks.sort(key=lambda x: (-x[1], x[2]))

    # NIFTYBEES ETF
    nb = yf.download("NIFTYBEES.NS", period="1d", interval="5m", progress=False)
    nb_prev = float(nb["Close"].iloc[-2])
    nb_now = float(nb["Close"].iloc[-1])
    nb_chg = nb_now - nb_prev
    nb_chg_pct = (nb_chg / nb_prev) * 100
    nb_direction = "UP" if nb_now > nb_prev else "DOWN"

    # NIFTY 50 index
    nsei = yf.download("^NSEI", period="1d", interval="5m", progress=False)
    nifty_price = float(nsei["Close"].iloc[-1])
    nifty_prev = float(nsei["Close"].iloc[-2])
    nifty_chg = nifty_price - nifty_prev
    nifty_chg_pct = (nifty_chg / nifty_prev) * 100

    expiry, atm_strike, total_vol, pcr, call_vol, put_vol = get_nifty_options_data(nifty_price)

    if bull_pct > 60 and nb_direction == "UP":
        signal = "🚀 STRONG BULLISH"
    elif bull_pct > 55 and nb_direction == "UP":
        signal = "📈 BULLISH"
    elif bear_pct > 60 and nb_direction == "DOWN":
        signal = "🔻 STRONG BEARISH"
    elif bear_pct > 55 and nb_direction == "DOWN":
        signal = "📉 BEARISH"
    else:
        signal = "⚖️ SIDEWAYS / CHOPPY"

    dominant_side, dominant_stocks, dominant_pct = None, [], 0.0
    if bull_pct >= THRESHOLD:
        dominant_side, dominant_stocks, dominant_pct = "BULLISH", bull_stocks, bull_pct
    elif bear_pct >= THRESHOLD:
        dominant_side, dominant_stocks, dominant_pct = "BEARISH", bear_stocks, bear_pct

    return {
        "nifty_price": nifty_price, "nifty_chg": nifty_chg, "nifty_chg_pct": nifty_chg_pct,
        "nb_now": nb_now, "nb_chg": nb_chg, "nb_chg_pct": nb_chg_pct, "nb_direction": nb_direction,
        "expiry": expiry, "atm_strike": atm_strike, "call_vol": call_vol, "put_vol": put_vol,
        "total_vol": total_vol, "pcr": pcr,
        "bullish_score": bullish_score, "bearish_score": bearish_score,
        "bull_pct": bull_pct, "bear_pct": bear_pct, "signal": signal,
        "dominant_side": dominant_side, "dominant_stocks": dominant_stocks, "dominant_pct": dominant_pct,
        "bull_stocks": bull_stocks, "bear_stocks": bear_stocks, "flat_stocks": flat_stocks,
    }


def stocks_to_df(stocks, side_label=None):
    rows = [{"Ticker": t, "Weight": w, "Price": p, "Chg%": c} for t, w, c, p in stocks]
    if side_label:
        for r in rows:
            r["Side"] = side_label
    return pd.DataFrame(rows)


# -------------------------------------------------------------------
# UI
# -------------------------------------------------------------------
st.title("📊 Nifty50 Market Pulse — Weighted Breadth Tracker")

with st.sidebar:
    st.header("Settings")
    auto_refresh = st.checkbox("Auto-refresh every 60s", value=False)
    manual_refresh = st.button("🔄 Refresh now")

if manual_refresh:
    st.cache_data.clear()

try:
    with st.spinner("Pulling live prices for 48 Nifty50 constituents..."):
        r = check_market_direction()
except Exception as e:
    st.error(f"Failed to fetch market data: {e}")
    st.stop()

st.caption(f"Snapshot: {datetime.now().strftime('%Y-%m-%d  %H:%M:%S')}")

c1, c2 = st.columns(2)
with c1:
    st.metric("NIFTY 50 Index (^NSEI)", f"{r['nifty_price']:,.2f}",
               f"{r['nifty_chg']:+.2f} ({r['nifty_chg_pct']:+.2f}%)")
with c2:
    st.metric("NIFTYBEES ETF", f"{r['nb_now']:.2f}",
               f"{r['nb_chg']:+.2f} ({r['nb_chg_pct']:+.2f}%) [{r['nb_direction']}]")

st.subheader("🎯 NIFTY Options")
if r["atm_strike"]:
    o1, o2, o3, o4 = st.columns(4)
    o1.metric("ATM Strike", f"{r['atm_strike']:,.0f}")
    o2.metric("Call Volume", f"{r['call_vol']:,}")
    o3.metric("Put Volume", f"{r['put_vol']:,}")
    o4.metric("Put/Call Ratio", r["pcr"])
    pcr_note = "⚠️ Elevated put activity" if r["pcr"] > 1.2 else ("🟢 Call-heavy" if r["pcr"] < 0.8 else "🔵 Balanced")
    st.caption(f"Expiry: {r['expiry']}  •  {pcr_note}")
else:
    st.info("Options data unavailable — yfinance has no reliable ^NSEI option chain (expected; see README).")

st.subheader("🏆 Breadth Score")
b1, b2 = st.columns(2)
b1.metric("Bull", f"{r['bullish_score']} pts", f"{r['bull_pct']:.1f}%")
b2.metric("Bear", f"{r['bearish_score']} pts", f"{r['bear_pct']:.1f}%")
st.progress(min(int(r["bull_pct"]), 100), text=f"Bullish breadth: {r['bull_pct']:.1f}%")

st.subheader(f"🔔 Signal: {r['signal']}")

st.markdown("---")
st.subheader(f"📋 75% Breadth Threshold — Major Movers (threshold = {THRESHOLD}%)")

if r["dominant_side"]:
    icon = "🟢" if r["dominant_side"] == "BULLISH" else "🔴"
    st.success(f"{icon} {r['dominant_side']} BREADTH: {r['dominant_pct']:.1f}%  (≥ {THRESHOLD}% threshold MET)")
    df = stocks_to_df(r["dominant_stocks"])
    df["Cum Weight %"] = (df["Weight"].cumsum() / TOTAL_WEIGHT * 100).round(1)
    st.dataframe(df.round(2), use_container_width=True, hide_index=True)
    st.caption(f"These {len(r['dominant_stocks'])} stocks account for {r['dominant_pct']:.1f}% of weighted breadth.")
else:
    st.warning(f"Neither side has reached {THRESHOLD}% threshold. "
               f"Bull breadth: {r['bull_pct']:.1f}% | Bear breadth: {r['bear_pct']:.1f}%")
    all_df = pd.concat([
        stocks_to_df(r["bull_stocks"], "🟢 BULL"),
        stocks_to_df(r["flat_stocks"], "⚪ FLAT"),
        stocks_to_df(r["bear_stocks"], "🔴 BEAR"),
    ], ignore_index=True).sort_values("Weight", ascending=False)
    st.dataframe(all_df.round(2), use_container_width=True, hide_index=True)

if auto_refresh:
    time.sleep(60)
    st.cache_data.clear()
    st.rerun()
