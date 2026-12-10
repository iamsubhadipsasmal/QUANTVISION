import streamlit as st
import plotly.graph_objects as go
from engine import scan_latest_patterns, compute_mtf_matrix
from live_feed import fetch_candles_fallback, fetch_oi_walls, INDEX_MAP

st.set_page_config(page_title="Nison Trap Engine v2.0 | NSE & BSE", layout="wide")

st.html("""
<style>
    .stApp { background-color: #F7F6F2; color: #1E2220; font-family: 'Inter', sans-serif; }
    .metric-card {
        background-color: #FFFFFF; border: 1px solid #E6E3DC;
        border-radius: 12px; padding: 16px 18px; box-shadow: 0 2px 8px rgba(0,0,0,0.03);
    }
    .card-label { font-size: 11px; text-transform: uppercase; letter-spacing: 0.08em; color: #6B706C; margin-bottom: 4px; }
    .card-value { font-size: 22px; font-weight: 600; color: #1E2220; }
    .badge-valid { background: #E6F4EA; color: #1E6B47; padding: 4px 10px; border-radius: 6px; font-weight: 600; font-size: 13px; }
    .badge-trap { background: #FCE8E6; color: #9B2226; padding: 4px 10px; border-radius: 6px; font-weight: 600; font-size: 13px; }
    .mtf-pill { display:inline-block; padding: 6px 14px; border-radius: 8px; font-size: 13px; font-weight: 600; margin-right: 10px; border: 1px solid #E6E3DC; background: #FFFFFF; }
    section[data-testid="stSidebar"] { background-color: #EFECE6; border-right: 1px solid #E2DFD7; }
</style>
""")

with st.sidebar:
    st.markdown("### Market Feed")
    selected_index = st.selectbox("Index", list(INDEX_MAP.keys()))
    timeframe = st.selectbox("Primary Chart Timeframe", ["5m", "15m", "1h", "1d"], index=1)
    period_map = {"5m": "5d", "15m": "1mo", "1h": "3mo", "1d": "1y"}

    st.markdown("---")
    st.markdown("### Option Chain OI Walls")
    st.caption("Leave 0 for auto-fetch, or enter exact Max Call/Put OI strikes from Groww.")
    manual_call = st.number_input("Max Call OI Strike (Ceiling)", min_value=0.0, value=0.0, step=50.0)
    manual_put = st.number_input("Max Put OI Strike (Floor)", min_value=0.0, value=0.0, step=50.0)
    st.button("Refresh Live Analysis", use_container_width=True)

# 1. Fetch Primary Candles, OI Walls & Multi-Timeframe Matrix
df_raw = fetch_candles_fallback(selected_index, interval=timeframe, period=period_map[timeframe])
spot_price = float(df_raw["Close"].iloc[-1])
oi_walls = fetch_oi_walls(selected_index, spot_price, manual_call, manual_put)
mtf_matrix = compute_mtf_matrix(selected_index, fetch_candles_fallback)
detections, df = scan_latest_patterns(df_raw, oi_walls, mtf_matrix, lookback_bars=15)

latest = df.iloc[-1]
prev = df.iloc[-2]
chg_pct = ((latest["Close"] - prev["Close"]) / prev["Close"]) * 100

st.markdown(f"## {selected_index} — Retail Trap & Nison Engine v2.0")
st.caption(f"Timeframe: {timeframe} | OI Source: {oi_walls['source']} | Multi-Timeframe Confluence Active")

# Top KPI Strip (Now includes OI Walls)
c1, c2, c3, c4 = st.columns(4)
with c1:
    st.html(f"<div class='metric-card'><div class='card-label'>Last Price</div><div class='card-value'>{latest['Close']:,.2f} <span style='font-size:13px;color:#6B706C;'>({chg_pct:+.2f}%)</span></div></div>")
with c2:
    st.html(f"<div class='metric-card'><div class='card-label'>Call OI Ceiling</div><div class='card-value' style='color:#9B2226;'>{oi_walls['call_wall']:,.0f}</div></div>")
with c3:
    st.html(f"<div class='metric-card'><div class='card-label'>Put OI Floor</div><div class='card-value' style='color:#2D6A4F;'>{oi_walls['put_wall']:,.0f}</div></div>")
with c4:
    st.html(f"<div class='metric-card'><div class='card-label'>RSI (14) / VWAP</div><div class='card-value'>{latest['RSI14']:.1f} <span style='font-size:13px;color:#6B706C;'>| {latest['VWAP']:,.0f}</span></div></div>")

# Multi-Timeframe Confluence Strip
def trend_color(t):
    return "#2D6A4F" if t == "BULLISH" else ("#9B2226" if t == "BEARISH" else "#6B706C")

mtf_html = "<div style='margin: 14px 0 18px 0;'><span style='font-size:12px;text-transform:uppercase;letter-spacing:0.08em;color:#6B706C;margin-right:12px;'><b>MTF Confluence Matrix:</b></span>"
for tf in ["5m", "15m", "1h"]:
    t_val = mtf_matrix[tf]["trend"]
    r_val = mtf_matrix[tf]["rsi"]
    mtf_html += f"<span class='mtf-pill'>{tf}: <span style='color:{trend_color(t_val)};'>{t_val}</span> (RSI {r_val})</span>"
mtf_html += "</div>"
st.html(mtf_html)

# Main Layout: Chart (Left) + Verdict Panel (Right)
col_chart, col_panel = st.columns([2.2, 1])
top_setup = detections[0] if detections else None
plot_df = df.tail(65)

with col_chart:
    x_labels = plot_df.index.strftime("%d %b %H:%M")
    y_min = min(float(plot_df["Low"].min()), oi_walls["put_wall"])
    y_max = max(float(plot_df["High"].max()), oi_walls["call_wall"])
    if top_setup:
        y_min = min(y_min, top_setup["invalidation"], top_setup["target"])
        y_max = max(y_max, top_setup["invalidation"], top_setup["target"])
    pad = (y_max - y_min) * 0.06

    fig = go.Figure()
    fig.add_trace(go.Candlestick(
        x=x_labels, open=plot_df["Open"], high=plot_df["High"],
        low=plot_df["Low"], close=plot_df["Close"],
        increasing_line_color="#2D6A4F", decreasing_line_color="#9B2226",
        increasing_fillcolor="#2D6A4F", decreasing_fillcolor="#9B2226",
        name=selected_index
    ))
    fig.add_trace(go.Scatter(x=x_labels, y=plot_df["EMA20"], line=dict(color="#4A5568", width=1.4), name="EMA 20"))
    fig.add_trace(go.Scatter(x=x_labels, y=plot_df["VWAP"], line=dict(color="#B08968", width=1.4, dash="dot"), name="VWAP"))

    # Plot Option Chain OI Walls
    fig.add_hline(y=oi_walls["call_wall"], line_dash="dot", line_color="#9B2226", line_width=2, annotation_text=f"Call OI Wall: {oi_walls['call_wall']:,.0f}")
    fig.add_hline(y=oi_walls["put_wall"], line_dash="dot", line_color="#2D6A4F", line_width=2, annotation_text=f"Put OI Wall: {oi_walls['put_wall']:,.0f}")

    if top_setup:
        fig.add_hline(y=top_setup["entry"], line_dash="solid", line_color="#1E2220", annotation_text=f"Entry: {top_setup['entry']}")
        fig.add_hline(y=top_setup["invalidation"], line_dash="dash", line_color="#9B2226", annotation_text=f"SL: {top_setup['invalidation']}")
        fig.add_hline(y=top_setup["target"], line_dash="dash", line_color="#2D6A4F", annotation_text=f"2R Target: {top_setup['target']}")

    fig.update_layout(
        template="plotly_white", paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF",
        height=540, margin=dict(l=15, r=15, t=25, b=15),
        xaxis_rangeslider_visible=False,
        xaxis=dict(type="category", nticks=8, showgrid=False),
        yaxis=dict(range=[y_min - pad, y_max + pad], autorange=False, showgrid=True, gridcolor="#F0EDE6"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
    )
    st.plotly_chart(fig, use_container_width=True)

with col_panel:
    st.markdown("### Active Setup Verdict")
    if top_setup:
        badge_cls = "badge-valid" if top_setup["verdict"] == "A+ VALID SETUP" else "badge-trap"
        win_txt = f"{top_setup['win_rate']}% ({top_setup['sample_size']} setups)" if top_setup["win_rate"] is not None else "Insufficient history"
        st.html(f"""
        <div class='metric-card'>
            <span class='{badge_cls}'>{top_setup['verdict']}</span>
            <h3 style='margin-top:12px;margin-bottom:4px;'>{top_setup['pattern']}</h3>
            <p style='color:#6B706C;font-size:13px;'>Bias: <b>{top_setup['bias']}</b> | Confluence Score: <b>{top_setup['score']}/100</b></p>
            <hr style='border:none;border-top:1px solid #ECE9E2;margin:12px 0;'>
            <p style='font-size:14px;margin:4px 0;'><b>Trigger Entry:</b> {top_setup['entry']:,.2f}</p>
            <p style='font-size:14px;margin:4px 0;color:#9B2226;'><b>Invalidation (SL):</b> {top_setup['invalidation']:,.2f}</p>
            <p style='font-size:14px;margin:4px 0;color:#2D6A4F;'><b>2R Target:</b> {top_setup['target']:,.2f}</p>
            <hr style='border:none;border-top:1px solid #ECE9E2;margin:12px 0;'>
            <p style='font-size:13px;color:#4A5568;'><b>NSE Historical Win-Rate (5-bar):</b> {win_txt}</p>
        </div>
        """)
        st.markdown("#### Trap & Confluence Audit")
        for r in top_setup["reasons"]:
            st.markdown(f"- {r}")
    else:
        st.info("No textbook Steve Nison pattern detected in the last 15 candles. Staying flat protects capital.")
