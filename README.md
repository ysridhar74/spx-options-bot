# SPX Options Paper Trader

A TradingView webhook bot that receives signals from the **Precision Sniper [WillyAlgoTrader]** indicator, simulates SPX 0DTE options trades using Black-Scholes pricing, and tracks performance in a web dashboard.

> **Status:** Paper simulation mode. Schwab integration planned for live trading.

---

## How It Works

```
TradingView Alert → ngrok/Azure → Flask Webhook → Trade Log → Dashboard
```

1. PrecSniper fires a Buy/Sell signal on your SPX 5m chart
2. TradingView sends a JSON alert to your webhook URL
3. The server fetches live SPX price from Yahoo Finance
4. Black-Scholes prices the nearest 0DTE 0.25-delta contract
5. Trade is logged with entry, SL, TP levels and option details
6. Dashboard shows open trades, P&L, win rate, and daily summary

---

## Setup

### 1. Clone and install
```bash
git clone https://github.com/yourusername/spx-options-bot.git
cd spx-options-bot
pip install -r requirements.txt
```

### 2. Configure environment
```bash
cp .env.example .env
# Edit .env with your values
```

### 3. Run locally with ngrok
```bash
# Terminal 1
python webhook_server.py

# Terminal 2
ngrok http --domain=your-domain.ngrok-free.dev 5000
```

### 4. Open dashboard
```
http://localhost:5000
```

---

## TradingView Alert Setup

**Indicator:** Precision Sniper [WillyAlgoTrader]
**Chart:** SPX, 5-minute
**Preset:** Conservative | HTF: 1H | Grade Filter: A+ and A

### Buy Call alert message:
```json
{"action":"buy_call","symbol":"SPX","qty":1,"dte_min":0,"dte_max":0,"delta_target":0.25,"entry":{{plot("Entry Price")}},"sl":{{plot("Stop Loss")}},"tp1":{{plot("TP1")}},"tp2":{{plot("TP2")}},"tp3":{{plot("TP3")}},"score":{{plot("Bull Score")}},"secret":"your_secret_here"}
```

### Buy Put alert message:
```json
{"action":"buy_put","symbol":"SPX","qty":1,"dte_min":0,"dte_max":0,"delta_target":0.25,"entry":{{plot("Entry Price")}},"sl":{{plot("Stop Loss")}},"tp1":{{plot("TP1")}},"tp2":{{plot("TP2")}},"tp3":{{plot("TP3")}},"score":{{plot("Bear Score")}},"secret":"your_secret_here"}
```

### Close alert message:
```json
{"action":"close","symbol":"SPX","reason":"sl_hit","secret":"your_secret_here"}
```

---

## Project Structure

```
spx-options-bot/
├── webhook_server.py        # Flask server + Black-Scholes pricer + UI
├── alpaca_client.py         # Alpaca API client (future use)
├── start.sh                 # Start server + ngrok in one command
├── requirements.txt
├── .env.example             # Copy to .env and fill in values
├── .gitignore
├── trade_log.json           # Auto-generated, not committed to git
└── tradingview_alert_templates.md
```

---

## Dashboard

Open `http://localhost:5000` to see:

- **Live SPX price** from Yahoo Finance
- **Open trades** with strike, premium, delta, cost per contract
- **Trade log** with entry/SL/TP levels, score, status, P&L
- **Daily summary** with win rate and total P&L per day

---

## Roadmap

- [x] TradingView webhook receiver
- [x] Black-Scholes option pricing
- [x] Trade log and dashboard UI
- [x] Yahoo Finance SPX price feed
- [ ] Azure App Service deployment
- [ ] Schwab API integration for live trading
- [ ] Automated stop-loss monitoring
- [ ] Email/SMS alerts on fills

---

## Important Notes

- `trade_log.json` is excluded from git — it stays on your machine
- `.env` is excluded from git — never commit your API keys
- This is a paper trading simulator — no real money is at risk
- SPX 0DTE options are only available Mon / Wed / Fri
