"""
Alpaca API Client
Connects to Alpaca paper trading and provides helper methods
for account info, options orders, and webhook handling.
"""

import os
import requests
from dotenv import load_dotenv

# Load credentials from .env
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), ".env"))

API_KEY    = os.getenv("ALPACA_API_KEY")
SECRET_KEY = os.getenv("ALPACA_SECRET_KEY")
BASE_URL   = os.getenv("ALPACA_BASE_URL", "https://paper-api.alpaca.markets")

HEADERS = {
    "APCA-API-KEY-ID":     API_KEY,
    "APCA-API-SECRET-KEY": SECRET_KEY,
    "Content-Type":        "application/json",
}


def get_account():
    """Return account details (buying power, equity, status, etc.)."""
    resp = requests.get(f"{BASE_URL}/v2/account", headers=HEADERS)
    resp.raise_for_status()
    return resp.json()


def get_positions():
    """Return all open positions."""
    resp = requests.get(f"{BASE_URL}/v2/positions", headers=HEADERS)
    resp.raise_for_status()
    return resp.json()


def get_orders(status="open", limit=20):
    """Return orders filtered by status ('open', 'closed', 'all')."""
    params = {"status": status, "limit": limit}
    resp = requests.get(f"{BASE_URL}/v2/orders", headers=HEADERS, params=params)
    resp.raise_for_status()
    return resp.json()


def place_order(symbol, qty, side, order_type="market", time_in_force="day", **kwargs):
    """
    Place a stock or options order.

    Parameters
    ----------
    symbol        : str   e.g. 'AAPL' or options OCC symbol
    qty           : int   number of contracts / shares
    side          : str   'buy' | 'sell'
    order_type    : str   'market' | 'limit' | 'stop' | 'stop_limit'
    time_in_force : str   'day' | 'gtc' | 'ioc' | 'fok'
    **kwargs      : any additional Alpaca order fields (e.g. limit_price)
    """
    payload = {
        "symbol":        symbol,
        "qty":           qty,
        "side":          side,
        "type":          order_type,
        "time_in_force": time_in_force,
        **kwargs,
    }
    resp = requests.post(f"{BASE_URL}/v2/orders", headers=HEADERS, json=payload)
    resp.raise_for_status()
    return resp.json()


def cancel_order(order_id):
    """Cancel an open order by ID."""
    resp = requests.delete(f"{BASE_URL}/v2/orders/{order_id}", headers=HEADERS)
    resp.raise_for_status()
    return {"status": "cancelled", "order_id": order_id}


# ── Quick connection test ──────────────────────────────────────────────────────
if __name__ == "__main__":
    import json

    print("Testing Alpaca connection …\n")
    acct = get_account()
    print(f"  Status      : {acct['status']}")
    print(f"  Equity      : ${float(acct['equity']):,.2f}")
    print(f"  Buying Power: ${float(acct['buying_power']):,.2f}")
    print(f"  Cash        : ${float(acct['cash']):,.2f}")
    print(f"  Currency    : {acct['currency']}")
    print("\n✅ Connection successful!")
