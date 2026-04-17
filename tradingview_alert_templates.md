# TradingView Alert Templates — SPX 0DTE Optimized

## Recommended Setup
- **Chart:** SPX, 5-minute timeframe
- **Preset:** Conservative
- **HTF Filter:** 1H
- **Grade Filter:** A+ and A
- **Webhook URL:** `https://espionage-clumsily-commodity.ngrok-free.dev/webhook`

---

## Alert 1 — Buy Call (Long Signal)

**Condition:** PrecSniper → Buy Signal → Greater Than → 0.5
**Trigger:** Once per bar close

Paste into Message field:
```
{"action":"buy_call","symbol":"SPX","qty":1,"dte_min":0,"dte_max":0,"delta_target":0.25,"entry":{{plot("Entry Price")}},"sl":{{plot("Stop Loss")}},"tp1":{{plot("TP1")}},"tp2":{{plot("TP2")}},"tp3":{{plot("TP3")}},"score":{{plot("Bull Score")}},"secret":"tv_alpaca_secret_2024"}
```

---

## Alert 2 — Buy Put (Short Signal)

**Condition:** PrecSniper → Sell Signal → Greater Than → 0.5
**Trigger:** Once per bar close

Paste into Message field:
```
{"action":"buy_put","symbol":"SPX","qty":1,"dte_min":0,"dte_max":0,"delta_target":0.25,"entry":{{plot("Entry Price")}},"sl":{{plot("Stop Loss")}},"tp1":{{plot("TP1")}},"tp2":{{plot("TP2")}},"tp3":{{plot("TP3")}},"score":{{plot("Bear Score")}},"secret":"tv_alpaca_secret_2024"}
```

---

## Alert 3 — Close Position (SL Hit)

**Condition:** PrecSniper → SL Hit → Greater Than → 0.5
**Trigger:** Once per bar close

Paste into Message field:
```
{"action":"close","symbol":"SPX","reason":"sl_hit","price":{{plot("Entry Price")}},"secret":"tv_alpaca_secret_2024"}
```

---

## Alert 4 — Close Position (TP3 Hit / Full Exit)

**Condition:** PrecSniper → TP3 Hit → Greater Than → 0.5
**Trigger:** Once per bar close

Paste into Message field:
```
{"action":"close","symbol":"SPX","reason":"tp3_hit","price":{{plot("Entry Price")}},"secret":"tv_alpaca_secret_2024"}
```

---

## What Each Field Means

| Field          | Source                        | Description                                              |
|----------------|-------------------------------|----------------------------------------------------------|
| `action`       | hardcoded                     | `buy_call`, `buy_put`, or `close`                        |
| `symbol`       | hardcoded                     | SPX                                                      |
| `qty`          | hardcoded                     | Number of contracts (start with 1)                       |
| `dte_min`      | hardcoded                     | 0 = 0DTE only                                            |
| `dte_max`      | hardcoded                     | 0 = 0DTE only                                            |
| `delta_target` | hardcoded                     | 0.25 = OTM, cheap premium, defined risk                  |
| `entry`        | `{{plot("Entry Price")}}`     | SPX price at signal bar close                            |
| `sl`           | `{{plot("Stop Loss")}}`       | Stop loss level from indicator (ATR/structure based)     |
| `tp1`          | `{{plot("TP1")}}`             | First take profit (1R)                                   |
| `tp2`          | `{{plot("TP2")}}`             | Second take profit (2R)                                  |
| `tp3`          | `{{plot("TP3")}}`             | Final target (3R)                                        |
| `score`        | `{{plot("Bull/Bear Score")}}` | Confluence score 0–10                                    |
| `secret`       | hardcoded                     | Must match WEBHOOK_SECRET in your .env                   |

---

## Example Payload the Bot Will Receive (Buy Call)

```json
{
  "action": "buy_call",
  "symbol": "SPX",
  "qty": 1,
  "dte_min": 0,
  "dte_max": 0,
  "delta_target": 0.25,
  "entry": 5042.50,
  "sl": 5028.75,
  "tp1": 5056.25,
  "tp2": 5070.00,
  "tp3": 5083.75,
  "score": 7.5,
  "secret": "tv_alpaca_secret_2024"
}
```

---

## 0DTE Tips for SPX

- **0DTE expires Mon / Wed / Fri** — on Tue/Thu there are no 0DTE SPX options, use `dte_max: 1` those days
- **0.25 delta** = roughly 25% chance of expiring ITM — cheap but fast-moving
- **Risk per trade:** with 0.25 delta, a 10pt SPX move ≈ $250 move per contract
- **Best hours:** 9:45–11:30am and 2:00–3:30pm ET — avoid noon chop
- **Do not hold past 3:30pm** — 0DTE theta decay accelerates sharply in final 30 min
