from django.shortcuts import render
import requests
import matplotlib.pyplot as plt
import io
import base64
from django.shortcuts import render
from django.conf import settings

API_BASE_URL = "https://stock.indianapi.in"


def stock_dashboard(request):
    # 1️⃣ Get NSE Most Active Stocks
    headers = {"X-Api-Key": settings.INDIAN_STOCK_API_KEY}
    response_active = requests.get(f"{API_BASE_URL}/NSE_most_active", headers=headers)
    active_data = response_active.json()

    # Convert percent_change to float for templates
    for stock in active_data:
        try:
            stock['percent_change'] = float(stock['percent_change'])
        except:
            stock['percent_change'] = 0.0

    # 2️⃣ Get NSE Price Shocker
    response_shocker = requests.get(f"{API_BASE_URL}/price_shockers", headers=headers)
    shocker_data = response_shocker.json().get("NSE_PriceShocker", [])

    # Convert percentChange to float
    for stock in shocker_data:
        try:
            stock['percentChange'] = float(stock['percentChange'])
        except:
            stock['percentChange'] = 0.0

    # 3️⃣ Create Price Shocker Bar Chart
    tickers = [s['nseCode'] for s in shocker_data]
    percent_changes = [s['percentChange'] for s in shocker_data]

    colors = ['green' if x >= 0 else 'red' for x in percent_changes]
    arrows = ['▲' if x >= 0 else '▼' for x in percent_changes]

    plt.figure(figsize=(12,6))
    bars = plt.bar(tickers, percent_changes, color=colors)

    # Add arrows inside bars
    for bar, arrow, value in zip(bars, arrows, percent_changes):
        height = bar.get_height()
        plt.text(bar.get_x() + bar.get_width()/2, height/2, f"{arrow} {abs(value):.2f}%", 
                 ha='center', va='center', color='white', fontweight='bold')

    plt.xticks(rotation=45, ha='right')
    plt.title("NSE Price Shocker (%)", fontsize=16, fontweight='bold')
    plt.ylabel("Percent Change")
    plt.tight_layout()

    buf_shocker = io.BytesIO()
    plt.savefig(buf_shocker, format='png', transparent=True)
    buf_shocker.seek(0)
    shocker_chart = base64.b64encode(buf_shocker.getvalue()).decode()
    plt.close()

    # 4️⃣ Create Most Active Stocks Price Chart
    tickers_active = [s['ticker'] for s in active_data]
    prices_active = [float(s['price']) for s in active_data]

    plt.figure(figsize=(12,6))
    plt.bar(tickers_active, prices_active, color='teal')
    plt.xticks(rotation=45, ha='right')
    plt.title("NSE Most Active Stocks - Price", fontsize=16, fontweight='bold')
    plt.tight_layout()

    buf_active = io.BytesIO()
    plt.savefig(buf_active, format='png', transparent=True)
    buf_active.seek(0)
    active_chart = base64.b64encode(buf_active.getvalue()).decode()
    plt.close()

    # 5️⃣ Pass charts and data to template
    context = {
        "shocker_chart": shocker_chart,
        "active_chart": active_chart,
        "stocks": active_data[:10],  # top 10 stocks
    }

    return render(request, "company_dashboard.html", context)