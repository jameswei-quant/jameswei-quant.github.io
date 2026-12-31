import pandas as pd
from ib_async import IB, Stock, MarketOrder, util

# ================= 設定區 =================
HOST = "127.0.0.1"
PORT = 7497          # 7497 = TWS 模擬盤 | 7496 = TWS 實盤 | 4002 = Gateway 模擬盤
CLIENT_ID = 10
SYMBOL = "SPY"
ORDER_DOLLARS = 5000 # 每次下單金額（USD）
FAST_SMA = 20
SLOW_SMA = 60
CHECK_SECONDS = 300  # 每 5 分鐘檢查一次
# =========================================

def run_bot():
    ib = IB()
    ib.connect(HOST, PORT, clientId=CLIENT_ID)
    contract = Stock(SYMBOL, "SMART", "USD")
    ib.qualifyContracts(contract)
    print(f"已連線 IBKR ({HOST}:{PORT})，開始監控 {SYMBOL} SMA {FAST_SMA}/{SLOW_SMA}")

    while True:
        try:
            # 1. 抓日線資料
            bars = ib.reqHistoricalData(
                contract,
                endDateTime="",
                durationStr="120 D",
                barSizeSetting="1 day",
                whatToShow="TRADES",
                useRTH=True,
                formatDate=1,
            )
            df = util.df(bars)
            df["fast"] = df["close"].rolling(FAST_SMA).mean()
            df["slow"] = df["close"].rolling(SLOW_SMA).mean()

            # 用上一根已收盤日線判斷
            prev = df.iloc[-2]
            signal_long = prev["fast"] > prev["slow"]
            price = float(df.iloc[-1]["close"])

            # 2. 查目前持股與未成交掛單
            positions = [p for p in ib.positions() if p.contract.symbol == SYMBOL]
            current_qty = int(positions[0].position) if positions else 0
            open_orders = [o for o in ib.openOrders() if o.action in ("BUY", "SELL")]

            print(f"[{pd.Timestamp.now().strftime('%H:%M:%S')}] SPY: {price:.2f} | Fast: {prev['fast']:.2f} | Slow: {prev['slow']:.2f} | 持股: {current_qty}")

            # 3. 避免重複下單
            if open_orders:
                print("尚有未成交掛單，略過本次檢查")
            elif signal_long and current_qty == 0:
                qty = max(1, int(ORDER_DOLLARS // price))
                print(f"黃金交叉 -> 市價買入 {qty} 股 {SYMBOL}")
                ib.placeOrder(contract, MarketOrder("BUY", qty))
            elif not signal_long and current_qty > 0:
                print(f"死亡交叉 -> 市價賣出 {current_qty} 股 {SYMBOL}")
                ib.placeOrder(contract, MarketOrder("SELL", current_qty))

        except Exception as e:
            print(f"發生錯誤: {e}")

        ib.sleep(CHECK_SECONDS)

if __name__ == "__main__":
    run_bot()
