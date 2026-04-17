"""
TradingView → SPX Options Paper Trader
---------------------------------------
Receives JSON alerts from TradingView, simulates SPX options trades
using real market data from Yahoo Finance, and logs everything for review.

NO real orders are placed. This is a paper trading / backtesting simulator.
Once testing is complete, Schwab integration will be added for live trading.

Run:
    python webhook_server.py

UI Dashboard:
    http://localhost:5000/
"""

import os
import json
import math
import logging
from datetime import date, timedelta, datetime
from flask import Flask, request, jsonify, render_template_string
from dotenv import load_dotenv
import requests as http

# ── Config ─────────────────────────────────────────────────────────────────────
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), ".env"))

WEBHOOK_SECRET       = os.getenv("WEBHOOK_SECRET", "changeme")
DEFAULT_DTE_MIN      = 0
DEFAULT_DTE_MAX      = 0
DEFAULT_DELTA_TARGET = 0.25

LOG_FILE = os.path.join(os.path.dirname(__file__), "trade_log.json")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

print(f"[CONFIG] WEBHOOK_SECRET loaded as: '{WEBHOOK_SECRET}'")
print(f"[CONFIG] Mode: PAPER SIMULATION (no real orders)")

app = Flask(__name__)


# ── Trade log ──────────────────────────────────────────────────────────────────

def load_log():
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, "r") as f:
            return json.load(f)
    return []

def save_log(entries):
    with open(LOG_FILE, "w") as f:
        json.dump(entries, f, indent=2)

def append_log(entry):
    entries = load_log()
    entries.append(entry)
    save_log(entries)

def update_log_entry(trade_id, updates):
    entries = load_log()
    for e in entries:
        if e.get("trade_id") == trade_id:
            e.update(updates)
            break
    save_log(entries)


# ── Yahoo Finance SPX data ─────────────────────────────────────────────────────

def get_spx_price():
    """Get current SPX price from Yahoo Finance."""
    try:
        url = "https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC"
        headers = {"User-Agent": "Mozilla/5.0"}
        r = http.get(url, headers=headers, timeout=5)
        data = r.json()
        price = data["chart"]["result"][0]["meta"]["regularMarketPrice"]
        return float(price)
    except Exception as e:
        log.error(f"Failed to get SPX price: {e}")
        return None


def get_spx_history(period="1d", interval="5m"):
    """Get SPX OHLCV history from Yahoo Finance."""
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC?range={period}&interval={interval}"
        headers = {"User-Agent": "Mozilla/5.0"}
        r = http.get(url, headers=headers, timeout=5)
        data = r.json()
        result = data["chart"]["result"][0]
        timestamps = result["timestamp"]
        closes = result["indicators"]["quote"][0]["close"]
        highs  = result["indicators"]["quote"][0]["high"]
        lows   = result["indicators"]["quote"][0]["low"]
        bars = []
        for i, ts in enumerate(timestamps):
            if closes[i] is not None:
                bars.append({
                    "time":  datetime.fromtimestamp(ts).isoformat(),
                    "close": closes[i],
                    "high":  highs[i],
                    "low":   lows[i],
                })
        return bars
    except Exception as e:
        log.error(f"Failed to get SPX history: {e}")
        return []


# ── Black-Scholes option pricer ────────────────────────────────────────────────

def norm_cdf(x):
    """Standard normal CDF approximation."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))

def black_scholes(S, K, T, r, sigma, option_type="call"):
    """
    Price a European option using Black-Scholes.
    S     = spot price
    K     = strike price
    T     = time to expiry in years
    r     = risk-free rate (e.g. 0.05)
    sigma = implied volatility (e.g. 0.15)
    """
    if T <= 0:
        if option_type == "call":
            return max(S - K, 0)
        else:
            return max(K - S, 0)
    d1 = (math.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * math.sqrt(T))
    d2 = d1 - sigma * math.sqrt(T)
    if option_type == "call":
        price = S * norm_cdf(d1) - K * math.exp(-r * T) * norm_cdf(d2)
    else:
        price = K * math.exp(-r * T) * norm_cdf(-d2) - S * norm_cdf(-d1)
    delta = norm_cdf(d1) if option_type == "call" else norm_cdf(d1) - 1
    return {"price": round(price, 2), "delta": round(delta, 3)}


def estimate_option_price(spx_price, option_type, delta_target, dte_days):
    """
    Estimate a realistic 0DTE SPX option price for the given delta target.
    Uses Black-Scholes with typical SPX IV (~15-20% for 0DTE).
    Returns strike, premium, delta.
    """
    sigma = 0.17        # ~17% IV typical for SPX 0DTE
    r     = 0.05        # risk-free rate
    T     = max(dte_days, 0.5) / 365.0  # time in years (min 0.5 day)

    # Find strike closest to target delta by scanning strikes
    best = None
    best_dist = 999

    # Scan strikes in $5 increments around current price
    for offset in range(-200, 201, 5):
        K = round(spx_price + offset)
        result = black_scholes(spx_price, K, T, r, sigma, option_type)
        if isinstance(result, dict):
            abs_delta = abs(result["delta"])
            dist = abs(abs_delta - delta_target)
            if dist < best_dist:
                best_dist = dist
                best = {"strike": K, "premium": result["price"], "delta": result["delta"]}

    return best


# ── Signal processing ──────────────────────────────────────────────────────────

def process_signal(data):
    """
    Simulate an options trade from a TradingView signal.
    Returns a trade log entry dict.
    """
    action       = data.get("action", "").lower()
    symbol       = (data.get("symbol") or "SPX").upper()
    qty          = int(data.get("qty", 1))
    entry_price  = data.get("entry")
    sl_price     = data.get("sl")
    tp1_price    = data.get("tp1")
    tp2_price    = data.get("tp2")
    tp3_price    = data.get("tp3")
    signal_score = data.get("score")
    close_reason = data.get("reason")
    dte_min      = int(data.get("dte_min",      DEFAULT_DTE_MIN))
    dte_max      = int(data.get("dte_max",      DEFAULT_DTE_MAX))
    delta_target = float(data.get("delta_target", DEFAULT_DELTA_TARGET))
    timestamp    = datetime.now().isoformat()
    trade_id     = datetime.now().strftime("%Y%m%d%H%M%S%f")

    # Get live SPX price
    spx_price = get_spx_price()
    log.info(f"SPX spot: {spx_price}")

    base_entry = {
        "trade_id":     trade_id,
        "timestamp":    timestamp,
        "symbol":       symbol,
        "action":       action,
        "qty":          qty,
        "spx_at_signal": spx_price,
        "entry_price":  entry_price,
        "sl":           sl_price,
        "tp1":          tp1_price,
        "tp2":          tp2_price,
        "tp3":          tp3_price,
        "score":        signal_score,
    }

    # ── CLOSE ──────────────────────────────────────────────────────────────────
    if action == "close":
        entry = {**base_entry, "type": "close", "reason": close_reason, "status": "closed"}
        # Find the last open trade and mark it closed
        entries = load_log()
        for e in reversed(entries):
            if e.get("status") == "open" and e.get("symbol") == symbol:
                close_spx = spx_price or 0
                open_spx  = e.get("spx_at_signal") or close_spx
                direction = 1 if e.get("type") == "call" else -1
                spx_move  = (close_spx - open_spx) * direction
                opt_entry = e.get("option_premium", 0) or 0
                # Rough P&L: delta × SPX move × 100 (one contract = 100 multiplier)
                delta_val = abs(e.get("option_delta", delta_target))
                pnl_per_contract = round(delta_val * spx_move * 100, 2)
                pnl_total = round(pnl_per_contract * e.get("qty", 1), 2)
                pnl_pct   = round((pnl_per_contract / (opt_entry * 100)) * 100, 1) if opt_entry else 0
                e.update({
                    "status":          "closed",
                    "close_reason":    close_reason,
                    "close_timestamp": timestamp,
                    "spx_at_close":    close_spx,
                    "spx_move":        round(spx_move, 2),
                    "pnl_per_contract": pnl_per_contract,
                    "pnl_total":       pnl_total,
                    "pnl_pct":         pnl_pct,
                    "result":          "win" if pnl_total > 0 else "loss" if pnl_total < 0 else "breakeven",
                })
                save_log(entries)
                log.info(f"Trade closed: {e['trade_id']} | P&L: ${pnl_total}")
                break
        return entry

    # ── BUY CALL / BUY PUT ─────────────────────────────────────────────────────
    option_type = "call" if action == "buy_call" else "put"

    # Simulate option pricing
    option_data = None
    if spx_price:
        dte_days    = (dte_min + dte_max) / 2.0 if dte_max > dte_min else dte_min
        option_data = estimate_option_price(spx_price, option_type, delta_target, dte_days)

    entry = {
        **base_entry,
        "type":             option_type,
        "delta_target":     delta_target,
        "dte_min":          dte_min,
        "dte_max":          dte_max,
        "option_strike":    option_data["strike"]    if option_data else None,
        "option_premium":   option_data["premium"]   if option_data else None,
        "option_delta":     option_data["delta"]     if option_data else None,
        "cost_per_contract": round(option_data["premium"] * 100, 2) if option_data else None,
        "total_cost":       round(option_data["premium"] * 100 * qty, 2) if option_data else None,
        "status":           "open",
        "result":           None,
        "pnl_total":        None,
        "pnl_pct":          None,
        "close_timestamp":  None,
        "spx_at_close":     None,
    }

    log.info(f"Signal recorded: {option_type.upper()} | SPX={spx_price} | "
             f"Strike={entry['option_strike']} | Premium=${entry['option_premium']} | "
             f"Delta={entry['option_delta']}")

    return entry


# ── Webhook endpoint ───────────────────────────────────────────────────────────

@app.route("/webhook", methods=["POST"])
def webhook():
    try:
        data = request.get_json(force=True)
    except Exception:
        return jsonify({"error": "Invalid JSON"}), 400

    log.info(f"Received: {json.dumps(data)}")

    received_secret = data.get("secret", "")
    if received_secret != WEBHOOK_SECRET:
        log.warning(f"Unauthorized — got: '{received_secret}'")
        return jsonify({"error": "Unauthorized"}), 403

    action = data.get("action", "").lower()
    if action not in ("buy_call", "buy_put", "close"):
        return jsonify({"error": f"Unknown action: '{action}'"}), 400

    entry = process_signal(data)
    append_log(entry)

    return jsonify({
        "status":  "recorded",
        "mode":    "paper_simulation",
        "trade_id": entry.get("trade_id"),
        "type":    entry.get("type"),
        "strike":  entry.get("option_strike"),
        "premium": entry.get("option_premium"),
        "delta":   entry.get("option_delta"),
        "cost":    entry.get("total_cost"),
        "spx":     entry.get("spx_at_signal"),
    })


# ── API endpoints ──────────────────────────────────────────────────────────────

@app.route("/api/trades", methods=["GET"])
def api_trades():
    return jsonify(load_log())

@app.route("/api/spx", methods=["GET"])
def api_spx():
    price = get_spx_price()
    bars  = get_spx_history("1d", "5m")
    return jsonify({"price": price, "bars": bars[-50:] if bars else []})

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "mode": "paper_simulation"})


# ── UI Dashboard ───────────────────────────────────────────────────────────────

@app.route("/")
def dashboard():
    return render_template_string(DASHBOARD_HTML)


DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>SPX Options Paper Trader</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: 'Segoe UI', sans-serif; background: #0d1117; color: #e6edf3; min-height: 100vh; }
  .header { background: #161b22; border-bottom: 1px solid #30363d; padding: 16px 24px; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; }
  .header h1 { font-size: 18px; font-weight: 600; color: #58a6ff; }
  .header .sub { font-size: 12px; color: #8b949e; margin-top: 2px; }
  .badge-paper { background: #6e40c9; color: #fff; font-size: 11px; padding: 3px 10px; border-radius: 20px; font-weight: 600; }
  .spx-price { font-size: 20px; font-weight: 700; color: #3fb950; }
  .refresh-btn { background: #21262d; border: 1px solid #30363d; color: #c9d1d9; padding: 6px 14px; border-radius: 6px; cursor: pointer; font-size: 13px; }
  .refresh-btn:hover { background: #30363d; }
  .container { max-width: 1400px; margin: 0 auto; padding: 24px; }
  .stats-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 16px; margin-bottom: 24px; }
  .stat-card { background: #161b22; border: 1px solid #30363d; border-radius: 10px; padding: 16px 20px; }
  .stat-card .label { font-size: 11px; color: #8b949e; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 6px; }
  .stat-card .value { font-size: 22px; font-weight: 700; }
  .stat-card .sub { font-size: 11px; color: #8b949e; margin-top: 4px; }
  .green { color: #3fb950; } .red { color: #f85149; } .blue { color: #58a6ff; } .gold { color: #d29922; } .white { color: #e6edf3; } .muted { color: #8b949e; }
  .section { background: #161b22; border: 1px solid #30363d; border-radius: 10px; margin-bottom: 24px; overflow: hidden; }
  .section-header { padding: 14px 20px; border-bottom: 1px solid #30363d; display: flex; align-items: center; justify-content: space-between; }
  .section-header h2 { font-size: 14px; font-weight: 600; color: #c9d1d9; }
  .cnt { font-size: 11px; background: #21262d; color: #8b949e; padding: 2px 8px; border-radius: 20px; }
  .filter-bar { padding: 12px 20px; border-bottom: 1px solid #30363d; display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  .filter-bar label { font-size: 12px; color: #8b949e; }
  .filter-bar input, .filter-bar select { background: #21262d; border: 1px solid #30363d; color: #c9d1d9; padding: 5px 10px; border-radius: 6px; font-size: 12px; }
  .filter-btn { background: #58a6ff; color: #000; border: none; padding: 5px 14px; border-radius: 6px; cursor: pointer; font-size: 12px; font-weight: 600; }
  .filter-btn.sec { background: #21262d; color: #c9d1d9; }
  .table-wrap { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th { padding: 10px 16px; text-align: left; font-size: 11px; color: #8b949e; text-transform: uppercase; letter-spacing: 0.5px; border-bottom: 1px solid #30363d; white-space: nowrap; }
  td { padding: 11px 16px; border-bottom: 1px solid #21262d; vertical-align: middle; white-space: nowrap; }
  tr:last-child td { border-bottom: none; }
  tr:hover td { background: #1c2128; }
  .badge-call  { background: #1a4028; color: #3fb950; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 600; }
  .badge-put   { background: #3d1a1a; color: #f85149; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 600; }
  .badge-close { background: #292617; color: #d29922; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 600; }
  .st-open  { color: #58a6ff; font-size:11px; }
  .st-closed { color: #8b949e; font-size:11px; }
  .score-bar { display:flex; align-items:center; gap:6px; }
  .score-track { width:50px; height:4px; background:#21262d; border-radius:2px; overflow:hidden; }
  .score-fill  { height:100%; border-radius:2px; }
  .empty { text-align:center; padding:48px; color:#8b949e; font-size:13px; }
  .empty .icon { font-size:32px; margin-bottom:8px; }
  .pnl-win  { color: #3fb950; font-weight: 700; }
  .pnl-loss { color: #f85149; font-weight: 700; }
  .pnl-be   { color: #8b949e; font-weight: 700; }
  .note { font-size: 11px; color: #8b949e; padding: 10px 20px; border-top: 1px solid #30363d; }
</style>
</head>
<body>

<div class="header">
  <div>
    <h1>🎯 SPX Options Paper Trader</h1>
    <div class="sub">PrecSniper Signals · Black-Scholes Pricing · Schwab integration coming soon</div>
  </div>
  <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">
    <div>
      <div style="font-size:11px;color:#8b949e;">SPX Live</div>
      <div class="spx-price" id="spx-price">Loading…</div>
    </div>
    <span class="badge-paper">● PAPER SIM</span>
    <button class="refresh-btn" onclick="loadAll()">↻ Refresh</button>
  </div>
</div>

<div class="container">

  <!-- Stats -->
  <div class="stats-grid">
    <div class="stat-card"><div class="label">Today's Signals</div><div class="value gold" id="stat-signals">—</div><div class="sub">Calls + Puts</div></div>
    <div class="stat-card"><div class="label">Open Trades</div><div class="value blue" id="stat-open">—</div></div>
    <div class="stat-card"><div class="label">Closed Trades</div><div class="value muted" id="stat-closed">—</div></div>
    <div class="stat-card"><div class="label">Today P&L</div><div class="value" id="stat-pnl">—</div><div class="sub">Simulated</div></div>
    <div class="stat-card"><div class="label">Win Rate</div><div class="value" id="stat-winrate">—</div></div>
    <div class="stat-card"><div class="label">Avg Score</div><div class="value gold" id="stat-score">—</div><div class="sub">Confluence</div></div>
  </div>

  <!-- Open Trades -->
  <div class="section">
    <div class="section-header">
      <h2>🟢 Open Trades</h2>
      <span class="cnt" id="open-count">0</span>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Time</th><th>Type</th><th>SPX Entry</th><th>Strike</th>
            <th>Premium</th><th>Delta</th><th>Cost</th>
            <th>SL</th><th>TP1</th><th>TP2</th><th>TP3</th><th>Score</th>
          </tr>
        </thead>
        <tbody id="open-tbody">
          <tr><td colspan="12" class="empty"><div class="icon">📭</div>No open trades</td></tr>
        </tbody>
      </table>
    </div>
    <div class="note">⚠️ P&L estimates use Black-Scholes with 17% IV. Actual results will vary based on real bid/ask spreads.</div>
  </div>

  <!-- Trade Log -->
  <div class="section">
    <div class="section-header">
      <h2>📋 Signal & Trade Log</h2>
      <span class="cnt" id="log-count">0 entries</span>
    </div>
    <div class="filter-bar">
      <label>Date:</label>
      <input type="date" id="filter-date"/>
      <label>Type:</label>
      <select id="filter-type">
        <option value="">All</option>
        <option value="call">Call</option>
        <option value="put">Put</option>
        <option value="close">Close</option>
      </select>
      <label>Result:</label>
      <select id="filter-result">
        <option value="">All</option>
        <option value="open">Open</option>
        <option value="win">Win</option>
        <option value="loss">Loss</option>
        <option value="breakeven">Breakeven</option>
      </select>
      <button class="filter-btn" onclick="renderLog()">Filter</button>
      <button class="filter-btn sec" onclick="clearFilter()">Clear</button>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Time</th><th>Type</th><th>SPX</th><th>Strike</th>
            <th>Premium</th><th>Delta</th><th>Cost</th>
            <th>SPX Entry</th><th>SL</th><th>TP1</th><th>TP2</th><th>TP3</th>
            <th>Score</th><th>Status</th><th>Result</th><th>P&L</th><th>P&L %</th>
          </tr>
        </thead>
        <tbody id="log-tbody">
          <tr><td colspan="17" class="empty"><div class="icon">📭</div>No signals yet. Waiting for TradingView alerts…</td></tr>
        </tbody>
      </table>
    </div>
  </div>

  <!-- Daily Summary -->
  <div class="section">
    <div class="section-header"><h2>📅 Daily Summary</h2></div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Date</th><th>Signals</th><th>Calls</th><th>Puts</th>
            <th>Closed</th><th>Wins</th><th>Losses</th><th>Win Rate</th>
            <th>Total P&L</th><th>Avg Score</th>
          </tr>
        </thead>
        <tbody id="summary-tbody">
          <tr><td colspan="10" class="empty">No data yet</td></tr>
        </tbody>
      </table>
    </div>
  </div>

</div>

<script>
let allTrades = [];

const fmt  = n => n == null ? '—' : '$' + Number(n).toLocaleString('en-US', {minimumFractionDigits:2,maximumFractionDigits:2});
const fmtN = n => n == null ? '—' : Number(n).toFixed(2);
const fmtD = iso => iso ? iso.substring(0,10) : '';
const fmtT = iso => {
  if (!iso) return '—';
  const d = new Date(iso);
  return d.toLocaleDateString('en-US',{month:'short',day:'numeric'}) + ' ' +
         d.toLocaleTimeString('en-US',{hour:'2-digit',minute:'2-digit'});
};

async function loadSPX() {
  try {
    const r = await fetch('/api/spx');
    const d = await r.json();
    const el = document.getElementById('spx-price');
    if (d.price) {
      el.textContent = '$' + Number(d.price).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
    } else {
      el.textContent = 'Market closed';
      el.style.color = '#8b949e';
    }
  } catch(e) { document.getElementById('spx-price').textContent = 'Unavailable'; }
}

async function loadTrades() {
  const r = await fetch('/api/trades');
  allTrades = await r.json();
  renderStats();
  renderOpen();
  renderLog();
  renderSummary();
  document.getElementById('log-count').textContent = allTrades.length + ' entries';
}

function renderStats() {
  const today = new Date().toISOString().substring(0,10);
  const todayTrades = allTrades.filter(t => fmtD(t.timestamp) === today && t.type !== 'close');
  const open   = allTrades.filter(t => t.status === 'open');
  const closed = allTrades.filter(t => t.result != null);
  const wins   = closed.filter(t => t.result === 'win');
  const todayPnl = allTrades
    .filter(t => fmtD(t.close_timestamp || t.timestamp) === today && t.pnl_total != null)
    .reduce((s,t) => s + t.pnl_total, 0);
  const scores = todayTrades.filter(t => t.score != null).map(t => parseFloat(t.score));
  const avgScore = scores.length ? (scores.reduce((a,b)=>a+b,0)/scores.length).toFixed(1) : '—';

  document.getElementById('stat-signals').textContent = todayTrades.length;
  document.getElementById('stat-open').textContent    = open.length;
  document.getElementById('stat-closed').textContent  = closed.length;

  const pnlEl = document.getElementById('stat-pnl');
  pnlEl.textContent = todayPnl !== 0 ? (todayPnl > 0 ? '+' : '') + fmt(todayPnl) : '—';
  pnlEl.className   = 'value ' + (todayPnl > 0 ? 'green' : todayPnl < 0 ? 'red' : 'muted');

  const wrEl = document.getElementById('stat-winrate');
  if (closed.length) {
    const wr = (wins.length / closed.length * 100).toFixed(0);
    wrEl.textContent = wr + '%';
    wrEl.className   = 'value ' + (wr >= 50 ? 'green' : 'red');
  } else { wrEl.textContent = '—'; wrEl.className = 'value muted'; }

  document.getElementById('stat-score').textContent = avgScore;
}

function renderOpen() {
  const open = allTrades.filter(t => t.status === 'open');
  document.getElementById('open-count').textContent = open.length;
  const tbody = document.getElementById('open-tbody');
  if (!open.length) {
    tbody.innerHTML = '<tr><td colspan="12" class="empty"><div class="icon">📭</div>No open trades</td></tr>';
    return;
  }
  tbody.innerHTML = open.map(t => {
    const badge = t.type === 'call' ? '<span class="badge-call">CALL</span>' : '<span class="badge-put">PUT</span>';
    const score = t.score != null ? parseFloat(t.score) : null;
    const sc    = score >= 7 ? '#3fb950' : score >= 5 ? '#d29922' : '#f85149';
    const scoreHtml = score != null
      ? `<div class="score-bar"><span style="color:${sc};font-weight:600;">${score.toFixed(1)}</span>
           <div class="score-track"><div class="score-fill" style="width:${score*10}%;background:${sc};"></div></div></div>`
      : '—';
    return `<tr>
      <td style="color:#8b949e;font-size:12px;">${fmtT(t.timestamp)}</td>
      <td>${badge}</td>
      <td>${t.spx_at_signal ? '$'+Number(t.spx_at_signal).toFixed(2) : '—'}</td>
      <td style="font-weight:600;">${t.option_strike ? '$'+t.option_strike : '—'}</td>
      <td style="color:#58a6ff;">${t.option_premium ? '$'+t.option_premium : '—'}</td>
      <td style="color:#d29922;">${fmtN(t.option_delta)}</td>
      <td>${t.total_cost ? '$'+t.total_cost : '—'}</td>
      <td>${fmt(t.entry_price)}</td>
      <td style="color:#f85149;">${fmt(t.sl)}</td>
      <td style="color:#3fb950;">${fmt(t.tp1)}</td>
      <td style="color:#3fb950;">${fmt(t.tp2)}</td>
      <td style="color:#3fb950;">${fmt(t.tp3)}</td>
      <td>${scoreHtml}</td>
    </tr>`;
  }).join('');
}

function renderLog() {
  const dateF   = document.getElementById('filter-date').value;
  const typeF   = document.getElementById('filter-type').value;
  const resultF = document.getElementById('filter-result').value;

  let rows = [...allTrades].reverse().filter(t => {
    if (dateF   && fmtD(t.timestamp) !== dateF) return false;
    if (typeF   && t.type !== typeF) return false;
    if (resultF === 'open'   && t.status !== 'open') return false;
    if (resultF && resultF !== 'open' && t.result !== resultF) return false;
    return true;
  });

  const tbody = document.getElementById('log-tbody');
  if (!rows.length) {
    tbody.innerHTML = '<tr><td colspan="17" class="empty"><div class="icon">📭</div>No entries match filter</td></tr>';
    return;
  }

  tbody.innerHTML = rows.map(t => {
    const badge = t.type === 'call'  ? '<span class="badge-call">CALL</span>'
                : t.type === 'put'   ? '<span class="badge-put">PUT</span>'
                : '<span class="badge-close">CLOSE</span>';

    const statusHtml = t.status === 'open'
      ? '<span class="st-open">🟢 Open</span>'
      : '<span class="st-closed">⚫ Closed</span>';

    const resultHtml = t.result === 'win'  ? '<span class="pnl-win">WIN</span>'
                     : t.result === 'loss' ? '<span class="pnl-loss">LOSS</span>'
                     : t.result === 'breakeven' ? '<span class="pnl-be">B/E</span>'
                     : '—';

    const pnl = t.pnl_total;
    const pnlHtml = pnl == null ? '—'
      : `<span class="${pnl>0?'pnl-win':pnl<0?'pnl-loss':'pnl-be'}">${pnl>0?'+':''}${fmt(pnl)}</span>`;
    const pnlPct = t.pnl_pct == null ? '—'
      : `<span class="${t.pnl_pct>0?'pnl-win':t.pnl_pct<0?'pnl-loss':'pnl-be'}">${t.pnl_pct>0?'+':''}${t.pnl_pct}%</span>`;

    const score = t.score != null ? parseFloat(t.score) : null;
    const sc    = score >= 7 ? '#3fb950' : score >= 5 ? '#d29922' : '#f85149';
    const scoreHtml = score != null
      ? `<span style="color:${sc};font-weight:600;">${score.toFixed(1)}</span>` : '—';

    return `<tr>
      <td style="color:#8b949e;font-size:12px;">${fmtT(t.timestamp)}</td>
      <td>${badge}</td>
      <td>${t.spx_at_signal ? '$'+Number(t.spx_at_signal).toFixed(2) : '—'}</td>
      <td style="font-weight:600;">${t.option_strike ? '$'+t.option_strike : '—'}</td>
      <td style="color:#58a6ff;">${t.option_premium ? '$'+t.option_premium : '—'}</td>
      <td style="color:#d29922;">${fmtN(t.option_delta)}</td>
      <td>${t.total_cost ? '$'+t.total_cost : '—'}</td>
      <td>${fmt(t.entry_price)}</td>
      <td style="color:#f85149;">${fmt(t.sl)}</td>
      <td style="color:#3fb950;">${fmt(t.tp1)}</td>
      <td style="color:#3fb950;">${fmt(t.tp2)}</td>
      <td style="color:#3fb950;">${fmt(t.tp3)}</td>
      <td>${scoreHtml}</td>
      <td>${statusHtml}</td>
      <td>${resultHtml}</td>
      <td>${pnlHtml}</td>
      <td>${pnlPct}</td>
    </tr>`;
  }).join('');
}

function renderSummary() {
  const byDate = {};
  allTrades.filter(t => t.type !== 'close').forEach(t => {
    const d = fmtD(t.timestamp);
    if (!byDate[d]) byDate[d] = {signals:0,calls:0,puts:0,closed:0,wins:0,losses:0,pnl:0,scores:[]};
    byDate[d].signals++;
    if (t.type === 'call') byDate[d].calls++;
    if (t.type === 'put')  byDate[d].puts++;
    if (t.result != null)  byDate[d].closed++;
    if (t.result === 'win')  byDate[d].wins++;
    if (t.result === 'loss') byDate[d].losses++;
    if (t.pnl_total != null) byDate[d].pnl += t.pnl_total;
    if (t.score != null) byDate[d].scores.push(parseFloat(t.score));
  });

  const dates = Object.keys(byDate).sort().reverse();
  const tbody = document.getElementById('summary-tbody');
  if (!dates.length) {
    tbody.innerHTML = '<tr><td colspan="10" class="empty">No data yet</td></tr>';
    return;
  }
  tbody.innerHTML = dates.map(d => {
    const s   = byDate[d];
    const wr  = s.closed ? (s.wins/s.closed*100).toFixed(0)+'%' : '—';
    const wrC = s.closed && s.wins/s.closed >= 0.5 ? 'green' : 'red';
    const avg = s.scores.length ? (s.scores.reduce((a,b)=>a+b,0)/s.scores.length).toFixed(1) : '—';
    const pnlC = s.pnl > 0 ? 'green' : s.pnl < 0 ? 'red' : 'muted';
    return `<tr>
      <td style="font-weight:600;color:#58a6ff;">${d}</td>
      <td>${s.signals}</td>
      <td style="color:#3fb950;">${s.calls}</td>
      <td style="color:#f85149;">${s.puts}</td>
      <td>${s.closed}</td>
      <td style="color:#3fb950;">${s.wins}</td>
      <td style="color:#f85149;">${s.losses}</td>
      <td class="${wrC}">${wr}</td>
      <td class="${pnlC}">${s.pnl !== 0 ? (s.pnl>0?'+':'')+fmt(s.pnl) : '—'}</td>
      <td style="color:#d29922;">${avg}</td>
    </tr>`;
  }).join('');
}

function clearFilter() {
  document.getElementById('filter-date').value  = '';
  document.getElementById('filter-type').value  = '';
  document.getElementById('filter-result').value = '';
  renderLog();
}

async function loadAll() {
  await Promise.all([loadSPX(), loadTrades()]);
}

document.getElementById('filter-date').value = new Date().toISOString().substring(0,10);
loadAll();
setInterval(loadAll, 30000);
</script>
</body>
</html>"""


# ── Entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    log.info(f"Starting SPX paper trader on port {port}")
    app.run(host="0.0.0.0", port=port, debug=False)
