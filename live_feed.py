import math
import requests
import yfinance as yf
import pandas as pd

INDEX_MAP = {
    "Nifty 50": {"yf": "^NSEI", "nse": "NIFTY", "step": 100},
    "Bank Nifty": {"yf": "^NSEBANK", "nse": "BANKNIFTY", "step": 500},
    "Sensex": {"yf": "^BSESN", "nse": None, "step": 500},
}

def fetch_candles_fallback(index_name: str, interval: str = "15m", period: str = "5d") -> pd.DataFrame:
    ticker = INDEX_MAP[index_name]["yf"]
    df = yf.download(ticker, period=period, interval=interval, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df[["Open", "High", "Low", "Close", "Volume"]].dropna()

def fetch_oi_walls(index_name: str, spot_price: float, manual_call: float = 0, manual_put: float = 0) -> dict:
    """
    Returns highest Call OI (Resistance Wall) and Put OI (Support Wall).
    Priority: 1) Manual Override -> 2) Public NSE Option Chain -> 3) Nearest Institutional Round Strikes.
    """
    if manual_call > 0 and manual_put > 0:
        return {"call_wall": manual_call, "put_wall": manual_put, "source": "Manual (Groww/Broker)"}

    nse_sym = INDEX_MAP[index_name]["nse"]
    if nse_sym:
        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Accept-Language": "en-US,en;q=0.9",
            }
            sess = requests.Session()
            sess.get("https://www.nseindia.com", headers=headers, timeout=4)
            r = sess.get(f"https://www.nseindia.com/api/option-chain-indices?symbol={nse_sym}", headers=headers, timeout=5)
            if r.status_code == 200:
                records = r.json()["filtered"]["data"]
                max_ce = max(records, key=lambda x: x.get("CE", {}).get("openInterest", 0))
                max_pe = max(records, key=lambda x: x.get("PE", {}).get("openInterest", 0))
                return {
                    "call_wall": float(max_ce["strikePrice"]),
                    "put_wall": float(max_pe["strikePrice"]),
                    "source": "Live NSE Option Chain",
                }
        except Exception:
            pass

    # Fallback: Nearest institutional psychological strikes
    step = INDEX_MAP[index_name]["step"]
    call_wall = float(math.ceil(spot_price / step) * step)
    put_wall = float(math.floor(spot_price / step) * step)
    if call_wall == put_wall:
        call_wall += step
        put_wall -= step
    return {"call_wall": call_wall, "put_wall": put_wall, "source": "Auto Round-Strike (Colab Fallback)"}
