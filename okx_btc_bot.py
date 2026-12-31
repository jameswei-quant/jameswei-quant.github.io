import time
import ccxt
import pandas as pd

# ================= 設定區（改成你自己的 OKX 模擬盤 API） =================
API_KEY = "YOUR_OKX_API_KEY"
SECRET_KEY = "YOUR_OKX_SECRET_KEY"
PASSPHRASE = "YOUR_OKX_PASSPHRASE"

SYMBOL = "BTC/USDT:USDT"   # OKX 永續合約代碼
TIMEFRAME = "1d"           # 日線；想測快一點可改 '15m' 或 '1h'
FAST_SMA = 20
SLOW_SMA = 60
ORDER_SIZE_USDT = 100      # 每次下單名目價值（USDT）
USE_DEMO = True            # True = OKX 模擬盤；False = 實盤（務必先測過再改）
CHECK_INTERVAL = 60        # 每 60 秒檢查一次
# =====================================================================

exchange = ccxt.okx({
    "apiKey": API_KEY,
    "secret": SECRET_KEY,
    "password": PASSPHRASE,
    "enableRateLimit": True,
    "options": {"defaultType": "swap"},
})
if USE_DEMO:
    exchange.set_sandbox_mode(True)

def get_current_position(symbol: str) -> float:
    """回傳目前 BTC 淨倉位張數（正=多單, 負=空單, 0=空倉）"""
    positions = exchange.fetch_positions([symbol])
    for p in positions:
        contracts = float(p.get("contracts") or 0)
        if contracts > 0:
            return contracts if p.get("side") == "long" else -contracts
    return 0.0

def run_bot():
    print(f"啟動 OKX BTC 機器人 | 模擬盤: {USE_DEMO} | 週期: {TIMEFRAME} | SMA {FAST_SMA}/{SLOW_SMA}")
    while True:
        try:
            # 1. 抓歷史 K 線（多抓幾根確保均線穩定）
            ohlcv = exchange.fetch_ohlcv(SYMBOL, timeframe=TIMEFRAME, limit=SLOW_SMA + 10)
            df = pd.DataFrame(ohlcv, columns=["ts", "open", "high", "low", "close", "vol"])
            df["fast"] = df["close"].rolling(FAST_SMA).mean()
            df["slow"] = df["close"].rolling(SLOW_SMA).mean()

            # 用「上一根已收盤」K 線判斷，避免前視偏誤與盤中假訊號
            prev = df.iloc[-2]
            signal_long = prev["fast"] > prev["slow"]
            price = float(df.iloc[-1]["close"])

            # 2. 查目前倉位
            pos = get_current_position(SYMBOL)
            market = exchange.market(SYMBOL)
            contract_size = float(market.get("contractSize") or 0.01)
            target_contracts = max(1, int(ORDER_SIZE_USDT / (price * contract_size)))

            print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 收盤價: {price:.1f} | Fast: {prev['fast']:.1f} | Slow: {prev['slow']:.1f} | 目前倉位: {pos}")

            # 3. 進出場邏輯（只做多 + 空倉；要做雙向可自行擴充）
            if signal_long and pos == 0:
                print(f"黃金交叉 -> 買入開多 {target_contracts} 張")
                exchange.create_market_buy_order(SYMBOL, target_contracts, {"tdMode": "cross"})
            elif not signal_long and pos > 0:
                print(f"死亡交叉 -> 賣出平多 {abs(pos)} 張")
                exchange.create_market_sell_order(SYMBOL, abs(pos), {"tdMode": "cross", "reduceOnly": True})

        except Exception as e:
            print(f"發生錯誤，稍後重試: {e}")

        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    run_bot()
