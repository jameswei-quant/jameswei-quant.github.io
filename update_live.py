import hashlib
import json
import os
from datetime import datetime, timezone
import numpy as np
import pandas as pd
import yfinance as yf

os.makedirs("data", exist_ok=True)


def calc_metrics(close: pd.Series, signal: pd.Series, fee_rate: float, start_capital: float = 10000.0, ann_factor: int = 365):
    ret = close.pct_change().fillna(0.0)
    pos = signal.shift(1).fillna(0.0)  # 防前視偏誤
    turnover = pos.diff().abs().fillna(0.0)
    strat_ret = pos * ret - turnover * fee_rate
    equity = start_capital * (1.0 + strat_ret).cumprod()
    bench = start_capital * (1.0 + ret).cumprod()

    cum_ret = (equity.iloc[-1] / start_capital - 1.0) * 100.0
    peak = equity.cummax()
    mdd = ((equity / peak - 1.0).min()) * 100.0

    days = max((close.index[-1] - close.index[0]).days, 1)
    cagr = ((equity.iloc[-1] / start_capital) ** (365.0 / days) - 1.0) * 100.0

    # --- 新增：機構級風險調整後指標 ---
    std = strat_ret.std()
    sharpe = (strat_ret.mean() / std) * np.sqrt(ann_factor) if std > 0 else 0.0

    downside = strat_ret[strat_ret < 0]
    down_std = downside.std()
    sortino = (strat_ret.mean() / down_std) * np.sqrt(ann_factor) if len(downside) > 1 and down_std > 0 else 0.0

    calmar = (cagr / abs(mdd)) if abs(mdd) > 0 else 0.0

    # 持倉期間的日勝率與盈虧比 (Profit Factor)
    active_ret = strat_ret[pos != 0]
    win_rate = (active_ret > 0).mean() * 100.0 if len(active_ret) > 0 else 0.0
    gross_profit = active_ret[active_ret > 0].sum()
    gross_loss = abs(active_ret[active_ret < 0].sum())
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else 0.0

    # 超過半年（回測）：按「每個月」取月底淨值；短期（Live 90天）：取約 15 個點
    if days > 180:
        eq_m = equity.groupby(equity.index.to_period("M")).last()
        bn_m = bench.groupby(bench.index.to_period("M")).last()
        labels = [str(p) for p in eq_m.index]
        series = [round(((v / start_capital) - 1.0) * 100.0, 2) for v in eq_m.values]
        bench_series = [round(((v / start_capital) - 1.0) * 100.0, 2) for v in bn_m.values]
    else:
        idx = np.linspace(0, len(close) - 1, min(15, len(close)), dtype=int)
        labels = [close.index[i].strftime("%m-%d") for i in idx]
        series = [round(((equity.iloc[i] / start_capital) - 1.0) * 100.0, 2) for i in idx]
        bench_series = [round(((bench.iloc[i] / start_capital) - 1.0) * 100.0, 2) for i in idx]

    return {
        "equity": f"{equity.iloc[-1]:,.2f}",
        "ret": f"{cum_ret:+,.2f}%",
        "mdd": f"{abs(mdd):.2f}%",
        "cagr": f"{cagr:+.2f}%",
        "fee": f"{fee_rate * 100:.2f}%",
        "sharpe": f"{sharpe:.2f}",
        "sortino": f"{sortino:.2f}",
        "calmar": f"{calmar:.2f}",
        "win_pf": f"{win_rate:.1f}% / {profit_factor:.2f}",
        "last_signal": int(signal.iloc[-1]),
        "labels": labels,
        "series": series,
        "bench": bench_series,
    }



def download_close(ticker: str, start: str) -> pd.Series:
    df = yf.download(ticker, start=start, auto_adjust=True, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df["Close"].dropna()


def main():
    btc = download_close("BTC-USD", "2016-01-01")
    spy = download_close("SPY", "2000-01-01")

    # 策略訊號
    btc_sma_sig = (btc.rolling(20).mean() > btc.rolling(60).mean()).astype(float)
    btc_ema_sig = (btc.ewm(span=12, adjust=False).mean() > btc.ewm(span=26, adjust=False).mean()).astype(float)
    spy_sma_sig = (spy.rolling(20).mean() > spy.rolling(60).mean()).astype(float)
    btc_bh_sig = pd.Series(1.0, index=btc.index)

    # 計算完整回測數據
    s_btc_sma = calc_metrics(btc, btc_sma_sig, fee_rate=0.001)
    s_btc_ema = calc_metrics(btc, btc_ema_sig, fee_rate=0.0005)
    s_spy_sma = calc_metrics(spy, spy_sma_sig, fee_rate=0.0001, ann_factor=252)
    s_btc_bh = calc_metrics(btc, btc_bh_sig, fee_rate=0.0)

    # 近 90 天當作模擬 Live 追蹤
    btc_90 = btc.iloc[-90:]
    spy_90 = spy.iloc[-90:]
    l_btc_sma = calc_metrics(btc_90, btc_sma_sig.iloc[-90:], fee_rate=0.001, start_capital=5000.0)
    l_btc_ema = calc_metrics(btc_90, btc_ema_sig.iloc[-90:], fee_rate=0.0005, start_capital=5000.0)
    l_spy_sma = calc_metrics(spy_90, spy_sma_sig.iloc[-90:], fee_rate=0.0001, start_capital=5000.0, ann_factor=252)
```[cite: 13]

    l_btc_bh = calc_metrics(btc_90, btc_bh_sig.iloc[-90:], fee_rate=0.0, start_capital=5000.0)

    def sig_text(val: int):
        return {"en": "Long position", "zh": "持有多單"} if val > 0 else {"en": "Flat, awaiting signal", "zh": "空倉等待訊號"}

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    payload = {
        "updated_at": now_str,
        "strategies": [
            {
                "id": "btc-sma",
                "name": "BTC SMA 20/60",
                "tag": {"en": "Trend Following", "zh": "趨勢跟隨"},
                "labels": s_btc_sma["labels"],
                "live": {**l_btc_sma, "status": sig_text(l_btc_sma["last_signal"])},
                "backtest": {**s_btc_sma, "status": {"en": "Historical (2016–Now)", "zh": "歷史回測 (2016–Now)"}},
                "bench": s_btc_sma["bench"],
            },
            {
                "id": "btc-ema",
                "name": "BTC EMA 12/26",
                "tag": {"en": "Momentum", "zh": "動能策略"},
                "labels": s_btc_ema["labels"],
                "live": {**l_btc_ema, "status": sig_text(l_btc_ema["last_signal"])},
                "backtest": {**s_btc_ema, "status": {"en": "Historical (2016–Now)", "zh": "歷史回測 (2016–Now)"}},
                "bench": s_btc_ema["bench"],
            },
            {
                "id": "spy-sma",
                "name": "IBKR SPY SMA",
                "tag": {"en": "US Equity ETF", "zh": "美股 ETF"},
                "labels": s_spy_sma["labels"],
                "live": {**l_spy_sma, "status": sig_text(l_spy_sma["last_signal"])},
                "backtest": {**s_spy_sma, "status": {"en": "Historical (2000–Now)", "zh": "歷史回測 (2000–Now)"}},
                "bench": s_spy_sma["bench"],
            },
            {
                "id": "btc-bh",
                "name": "BTC Buy & Hold",
                "tag": {"en": "Benchmark", "zh": "基準對照"},
                "labels": s_btc_bh["labels"],
                "live": {**l_btc_bh, "status": {"en": "Benchmark tracking", "zh": "基準追蹤"}},
                "backtest": {**s_btc_bh, "status": {"en": "Historical (2016–Now)", "zh": "歷史回測 (2016–Now)"}},
                "bench": s_btc_bh["bench"],
            },
        ],
    }

    with open("data/live_data.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    # 寫入不可篡改的時間戳雜湊紀錄
    log_row = f"{now_str},{int(btc_sma_sig.iloc[-1])},{int(btc_ema_sig.iloc[-1])},{int(spy_sma_sig.iloc[-1])}"
    sig_hash = hashlib.sha256(log_row.encode("utf-8")).hexdigest()[:16]
    log_path = "data/signal_log.csv"
    header_needed = not os.path.exists(log_path)
    with open(log_path, "a", encoding="utf-8") as f:
        if header_needed:
            f.write("timestamp_utc,btc_sma_sig,btc_ema_sig,spy_sma_sig,sha256_prefix\n")
        f.write(f"{log_row},{sig_hash}\n")

    print("Updated data/live_data.json and data/signal_log.csv")


if __name__ == "__main__":
    main()
