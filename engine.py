import talib
import numpy as np
import pandas as pd

NISON_PATTERNS = {
    "Rising / Falling Three Methods": talib.CDLRISEFALL3METHODS,
    "Marubozu": talib.CDLMARUBOZU,
    "Abandoned Baby": talib.CDLABANDONEDBABY,
    "Three Inside Up / Down": talib.CDL3INSIDE,
    "Three Outside Up / Down": talib.CDL3OUTSIDE,
    "Mat Hold": talib.CDLMATHOLD,
    "Engulfing": talib.CDLENGULFING,
    "Morning / Evening Star": talib.CDLMORNINGSTAR,
}

def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    c = df["Close"].values.astype(float)
    h = df["High"].values.astype(float)
    l = df["Low"].values.astype(float)
    v = df["Volume"].values.astype(float) if "Volume" in df.columns else np.ones(len(df))

    df["EMA20"] = talib.EMA(c, timeperiod=20)
    df["EMA50"] = talib.EMA(c, timeperiod=50)
    df["RSI14"] = talib.RSI(c, timeperiod=14)
    df["ATR14"] = talib.ATR(h, l, c, timeperiod=14)

    typical_price = (h + l + c) / 3.0
    vol_safe = np.where(v > 0, v, 1.0)
    df["VWAP"] = np.cumsum(typical_price * vol_safe) / np.cumsum(vol_safe)
    return df

def backtest_pattern_winrate(df: pd.DataFrame, func, forward_bars: int = 5) -> dict:
    o, h, l, c = (
        df["Open"].values.astype(float),
        df["High"].values.astype(float),
        df["Low"].values.astype(float),
        df["Close"].values.astype(float),
    )
    signals = func(o, h, l, c)
    idxs = np.where(signals != 0)[0]
    wins, total = 0, 0
    for i in idxs:
        if i + forward_bars >= len(df):
            continue
        direction = 1 if signals[i] > 0 else -1
        if (c[i + forward_bars] - c[i]) * direction > 0:
            wins += 1
        total += 1
    win_rate = round((wins / total) * 100, 1) if total > 0 else None
    return {"win_rate": win_rate, "sample_size": total}

def compute_mtf_matrix(index_name: str, fetch_fn) -> dict:
    """Runs trend & RSI analysis across 5m, 15m, and 1h simultaneously."""
    tf_configs = [("5m", "5d"), ("15m", "1mo"), ("1h", "3mo")]
    matrix = {}
    for tf, period in tf_configs:
        try:
            df_tf = compute_indicators(fetch_fn(index_name, interval=tf, period=period))
            last = df_tf.iloc[-1]
            if last["Close"] > last["EMA20"] and last["EMA20"] > last["EMA50"]:
                trend = "BULLISH"
            elif last["Close"] < last["EMA20"] and last["EMA20"] < last["EMA50"]:
                trend = "BEARISH"
            else:
                trend = "SIDEWAYS"
            matrix[tf] = {"trend": trend, "rsi": round(float(last["RSI14"]), 1)}
        except Exception:
            matrix[tf] = {"trend": "N/A", "rsi": 0.0}
    return matrix

def evaluate_retail_trap(df: pd.DataFrame, idx: int, bias: str, oi_walls: dict, mtf_matrix: dict) -> dict:
    row = df.iloc[idx]
    score = 75
    reasons = []
    close_px = float(row["Close"])

    # 1. Option Chain OI Wall Trap Check (-30 penalty within 50 pts of opposing wall)
    call_wall = oi_walls["call_wall"]
    put_wall = oi_walls["put_wall"]
    dist_to_call = call_wall - close_px
    dist_to_put = close_px - put_wall

    if bias == "BULLISH" and 0 <= dist_to_call <= 50:
        score -= 30
        reasons.append(f"OI WALL TRAP: Only {dist_to_call:.1f} pts below Call OI Ceiling ({call_wall:,.0f}).")
    elif bias == "BEARISH" and 0 <= dist_to_put <= 50:
        score -= 30
        reasons.append(f"OI WALL TRAP: Only {dist_to_put:.1f} pts above Put OI Floor ({put_wall:,.0f}).")
    else:
        reasons.append(f"Clear of OI Walls (Call: {call_wall:,.0f} | Put: {put_wall:,.0f}).")

    # 2. Multi-Timeframe (1h Big Picture) Alignment Check
    htf_trend = mtf_matrix.get("1h", {}).get("trend", "SIDEWAYS")
    if htf_trend == bias:
        score += 15
        reasons.append(f"1h Big Picture aligned ({htf_trend}).")
    elif htf_trend != "SIDEWAYS" and htf_trend != "N/A":
        score -= 20
        reasons.append(f"MTF CONFLICT: Fighting the 1h {htf_trend} trend.")

    # 3. VWAP & RSI Exhaustion Check
    vwap_dist_pct = ((close_px - row["VWAP"]) / row["VWAP"]) * 100
    rsi = float(row["RSI14"])
    if bias == "BULLISH" and vwap_dist_pct > 0.85:
        score -= 20
        reasons.append(f"Overextended +{vwap_dist_pct:.2f}% above VWAP (mean-reversion risk).")
    elif bias == "BEARISH" and vwap_dist_pct < -0.85:
        score -= 20
        reasons.append(f"Overextended {vwap_dist_pct:.2f}% below VWAP (short-squeeze risk).")

    if bias == "BULLISH" and rsi > 70:
        score -= 15
        reasons.append(f"RSI overbought ({rsi:.1f}) — late retail chasing.")
    elif bias == "BEARISH" and rsi < 30:
        score -= 15
        reasons.append(f"RSI oversold ({rsi:.1f}) — late shorting into exhaustion.")

    score = max(0, min(100, score))
    verdict = "A+ VALID SETUP" if score >= 65 else "RETAIL TRAP WARNING"
    return {"score": score, "verdict": verdict, "reasons": reasons}

def scan_latest_patterns(df: pd.DataFrame, oi_walls: dict, mtf_matrix: dict, lookback_bars: int = 15):
    df = compute_indicators(df)
    o, h, l, c = (
        df["Open"].values.astype(float),
        df["High"].values.astype(float),
        df["Low"].values.astype(float),
        df["Close"].values.astype(float),
    )

    detections = []
    start_idx = max(50, len(df) - lookback_bars)

    for name, func in NISON_PATTERNS.items():
        signals = func(o, h, l, c)
        for idx in range(len(df) - 1, start_idx - 1, -1):
            sig = signals[idx]
            if sig != 0:
                bias = "BULLISH" if sig > 0 else "BEARISH"
                trap_eval = evaluate_retail_trap(df, idx, bias, oi_walls, mtf_matrix)
                bt = backtest_pattern_winrate(df, func, forward_bars=5)

                entry = float(c[idx])
                atr = float(df["ATR14"].iloc[idx]) if not np.isnan(df["ATR14"].iloc[idx]) else entry * 0.002
                invalidation = float(l[idx] - 0.15 * atr) if bias == "BULLISH" else float(h[idx] + 0.15 * atr)
                risk = abs(entry - invalidation)
                target = entry + (2.0 * risk) if bias == "BULLISH" else entry - (2.0 * risk)

                detections.append({
                    "pattern": name,
                    "bias": bias,
                    "index_pos": idx,
                    "timestamp": df.index[idx],
                    "entry": round(entry, 2),
                    "invalidation": round(invalidation, 2),
                    "target": round(target, 2),
                    "score": trap_eval["score"],
                    "verdict": trap_eval["verdict"],
                    "reasons": trap_eval["reasons"],
                    "win_rate": bt["win_rate"],
                    "sample_size": bt["sample_size"],
                })
                break

    detections.sort(key=lambda x: x["index_pos"], reverse=True)
    return detections, df
