#!/bin/bash
# ─────────────────────────────────────────────────────────────────
# start.sh — Launch the Alpaca webhook server + ngrok tunnel
#
# Usage:
#   chmod +x start.sh
#   ./start.sh
#
# Requirements:
#   pip install flask requests python-dotenv
#   ngrok installed: https://ngrok.com/download
# ─────────────────────────────────────────────────────────────────

set -e

PORT=5000
NGROK_DOMAIN="espionage-clumsily-commodity.ngrok-free.dev"

# Add ngrok auth token (safe to run every time)
ngrok config add-authtoken 3CRBhx8Uf0p3CBtcB6SGL6Vu8Uh_96kSdPapStLipKkHnZDp 2>/dev/null

echo "🚀 Starting Alpaca webhook server on port $PORT..."
python3 webhook_server.py &
SERVER_PID=$!

sleep 1

echo "🌐 Opening ngrok tunnel on fixed domain..."
ngrok http --domain=$NGROK_DOMAIN $PORT &
NGROK_PID=$!

sleep 2

echo ""
echo "✅ Webhook ready!"
echo ""
echo "   Webhook URL:  https://$NGROK_DOMAIN/webhook"
echo "   Health check: https://$NGROK_DOMAIN/health"
echo ""
echo "   ✂️  Paste this into TradingView alert → Webhook URL:"
echo "   https://$NGROK_DOMAIN/webhook"
echo ""
echo "Press Ctrl+C to stop."

# Wait for both processes
wait $SERVER_PID $NGROK_PID
