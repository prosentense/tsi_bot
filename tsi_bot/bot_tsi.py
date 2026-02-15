import time
import requests
from datetime import datetime, timedelta, timezone
import numpy as np
import pandas as pd
import yfinance as yf
import pytz

# ==============================
# CONFIG
# ==============================

SYMBOLS = {
    "BTCUSD": "BTC-USD",
    "EURUSD": "EURUSD=X",
    "USDJPY": "USDJPY=X",
    "GBPUSD": "GBPUSD=X",
    "USDCAD": "USDCAD=X",
    "AUDUSD": "AUDUSD=X",
    "XAUUSD": "GC=F",
}

INTERVALS = ["15m", "4h"]
PERIOD = "7d"
LENGTH = 14
TARGET_TZ = "Asia/Singapore"
TSI_THRESHOLD = 0.75  # Ngưỡng cảnh báo

TELEGRAM_TOKEN = "8505187575:AAEkmk8S_3ugOuOU4Ps-6VkwoFypZHRaIVU"
CHAT_ID = "7038577062"

# ==============================
# HÀM GỬI TIN NHẮN
# ==============================

def send_telegram(message: str):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": message,
        "parse_mode": "Markdown"
    }
    r = requests.post(url, json=payload, timeout=10)
    if r.status_code != 200:
        raise Exception(f"Telegram error: {r.text}")

# ==============================
# CORE LOGIC
# ==============================

def drop_partial_last_bar(df: pd.DataFrame, interval: str) -> pd.DataFrame:
    if df.empty:
        return df

    last_ts = df.index[-1]

    try:
        if interval.endswith("m"):
            minutes = int(interval[:-1])
        elif interval.endswith("h"):
            minutes = int(interval[:-1]) * 60
        elif interval.endswith("d"):
            minutes = 24 * 60
        else:
            minutes = 15
    except:
        minutes = 15

    safety = timedelta(minutes=int(minutes * 0.8))

    if last_ts.tzinfo is not None:
        now = datetime.now(timezone.utc).astimezone(last_ts.tzinfo)
    else:
        now = datetime.now(timezone.utc)

    if now - last_ts < safety:
        return df.iloc[:-1]

    return df

def compute_tsi_correlation(close: pd.Series, length: int) -> pd.Series:
    if length < 2:
        raise ValueError("length must be >= 2")

    close = close.astype(float)
    bar_index = pd.Series(np.arange(len(close)), index=close.index, dtype=float)

    tsi = close.rolling(window=length, min_periods=length).corr(bar_index)

    if isinstance(tsi, pd.DataFrame):
        tsi = tsi.squeeze()

    return tsi

def fetch_close_series(symbol: str, interval: str) -> pd.Series:
    data = yf.download(symbol, period=PERIOD, interval=interval, progress=False)

    if data.empty:
        raise ValueError(f"No data for {symbol} at interval {interval}")

    if "Close" in data.columns:
        close = data["Close"]
    else:
        numeric_cols = data.select_dtypes(include=[np.number]).columns
        close = data[numeric_cols[0]]

    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]

    return close.dropna()

def convert_timestamp_to_tz(ts: pd.Timestamp) -> pd.Timestamp:
    tz = pytz.timezone(TARGET_TZ)
    ts = pd.Timestamp(ts)

    if ts.tz is None:
        ts = ts.tz_localize("UTC").tz_convert(tz)
    else:
        ts = ts.tz_convert(tz)

    return ts

# ==============================
# DASHBOARD
# ==============================

def build_dashboard() -> str:
    message = "📊 *TSI Alert Dashboard*\n\n"

    for name, yf_symbol in SYMBOLS.items():
        try:
            # TSI M15
            close_m15 = fetch_close_series(yf_symbol, "15m")
            close_m15_df = drop_partial_last_bar(close_m15.to_frame(name="Close"), "15m")
            if close_m15_df.empty or len(close_m15_df) < LENGTH:
                continue
            tsi_m15_series = compute_tsi_correlation(close_m15_df["Close"], LENGTH).dropna()
            if tsi_m15_series.empty:
                continue
            tsi_M15 = float(tsi_m15_series.iloc[-1])
            ts_M15 = convert_timestamp_to_tz(tsi_m15_series.index[-1]).strftime("%d/%m/%Y %H:%M")

            # TSI H4
            close_h4 = fetch_close_series(yf_symbol, "4h")
            close_h4_df = drop_partial_last_bar(close_h4.to_frame(name="Close"), "4h")
            if close_h4_df.empty or len(close_h4_df) < LENGTH:
                tsi_H4 = None
                ts_H4 = "-"
            else:
                tsi_h4_series = compute_tsi_correlation(close_h4_df["Close"], LENGTH).dropna()
                tsi_H4 = float(tsi_h4_series.iloc[-1]) if not tsi_h4_series.empty else None
                ts_H4 = convert_timestamp_to_tz(tsi_h4_series.index[-1]).strftime("%d/%m/%Y %H:%M") if tsi_H4 is not None else "-"

            # Chỉ gửi nếu bất kỳ khung nào vượt ngưỡng
            condition = (
                abs(tsi_M15) > TSI_THRESHOLD or
                (tsi_H4 is not None and abs(tsi_H4) > TSI_THRESHOLD)
            )

            if condition:
                message += f"**{name}**\n"
                message += f"  15m: {tsi_M15:.6f} (Time: {ts_M15})\n"
                if tsi_H4 is not None:
                    message += f"  4h : {tsi_H4:.6f} (Time: {ts_H4})\n"
                else:
                    message += f"  4h : -\n"
                message += "\n"

        except Exception as e:
            continue

    current_time = datetime.now(timezone.utc).astimezone(pytz.timezone(TARGET_TZ))
    formatted_current_time = current_time.strftime("%d/%m/%Y %H:%M")
    message += f"🕒 Report Time: {formatted_current_time}"
    return message

# ==============================
# MAIN LOOP
# ==============================

def main():
    print("Starting bot...")

    while True:
        current_time = datetime.now(timezone.utc).astimezone(pytz.timezone(TARGET_TZ))
        print("Running at:", current_time.strftime("%d/%m/%Y %H:%M"))

        dashboard = build_dashboard()
        send_telegram(dashboard)

        print("Sent dashboard. Sleeping 15 minutes...\n")
        time.sleep(900)


if __name__ == "__main__":
    main()
