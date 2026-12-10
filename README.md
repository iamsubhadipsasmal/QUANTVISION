# QUANTVISION — Retail Trap & Nison Analysis Engine

A modular, quantitative Indian stock market analysis engine (**Nifty 50**, **Bank Nifty**, **Sensex**) that combines textbook **Steve Nison Japanese candlestick patterns** with institutional **Option Chain OI Walls**, **VWAP/RSI exhaustion filters**, and a **Multi-Timeframe (5m / 15m / 1h) Confluence Matrix** to filter out low-probability retail traps.

---

## Key Features

- **Steve Nison Pattern Recognition (`TA-Lib`):** Automatically scans high-probability formations including *Engulfing*, *Marubozu*, *Morning/Evening Star*, *Abandoned Baby*, *Three Inside/Outside Up & Down*, *Mat Hold*, and *Rising/Falling Three Methods*.
- **Option Chain OI Wall Trap Filter:** Detects when a bullish or bearish setup forms within 50 points of the highest Call OI (resistance ceiling) or Put OI (support floor) and automatically deducts `-30` points from the Confluence Score to flag **RETAIL TRAP WARNING**.
- **Multi-Timeframe Confluence Matrix:** Simultaneously evaluates `5m`, `15m`, and `1h` trend alignment (EMA 20 / EMA 50) and RSI (14) so lower-timeframe signals are never taken blindly against the higher-timeframe trend.
- **Automated Risk & Historical Backtesting:** Calculates ATR-adjusted invalidation (Stop-Loss) levels, `2R` targets, and live 5-bar historical win rates on NSE/BSE data.
- **Soft-Premium Interactive Dashboard:** Built with Streamlit and Plotly, featuring gap-free candlestick charts, plotted OI walls, EMA 20, VWAP, and an Active Setup Verdict audit panel.

---

## Architecture

```text
QUANTVISION/
├── app.py              # Soft-premium Streamlit & Plotly dashboard UI
├── engine.py           # TA-Lib pattern scanner, Retail Trap scorer, MTF matrix & backtester
├── live_feed.py        # 3-Tier market data & Option Chain OI Wall fetcher
├── requirements.txt    # Python dependencies
└── .gitignore          # Excludes local caches, logs, and API secrets
