import requests
import io
import base64
import concurrent.futures
import matplotlib
matplotlib.use("Agg")  # avoid tkinter issues
import matplotlib.pyplot as plt

from django.shortcuts import render
from django.http import JsonResponse
from django.conf import settings
from django.views.decorators.csrf import csrf_exempt

from .models import FinancialStatement, FinancialRatio, HistoricalStat


API_BASE_URL = "https://stock.indianapi.in"


# -----------------------------
# Helpers
# -----------------------------
def to_float(val):
    """Convert strings like '90,788' or '13%' to float safely."""
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    val = str(val).replace(",", "").replace("Rs.", "").strip()
    if val.endswith("%"):
        try:
            return float(val[:-1]) / 100.0
        except:
            return 0.0
    try:
        return float(val)
    except:
        return 0.0


def calculate_ratios_helper(company_name):
    """Compute financial ratios from the latest available statements in DB."""
    statements = {}
    for stype in ["balancesheet", "cashflow", "quarter_results", "yoy_results"]:
        latest = (
            FinancialStatement.objects.filter(company_name=company_name, stats_type=stype)
            .order_by("-created_at")
            .first()
        )
        if latest:
            statements[stype] = latest.response_data

    if not statements:
        return None

    balancesheet = statements.get("balancesheet", {})
    yoy = statements.get("yoy_results", {})

    # Extract Balance Sheet fields
    equity = to_float(balancesheet.get("share_capital")) + to_float(balancesheet.get("reserves"))
    borrowings = to_float(balancesheet.get("borrowings"))
    other_liabilities = to_float(balancesheet.get("other_liabilities"))
    total_liabilities = to_float(balancesheet.get("total_liabilities"))
    total_assets = to_float(balancesheet.get("total_assets"))

    # Extract YoY fields
    net_sales = to_float(yoy.get("sales"))
    expenses = to_float(yoy.get("expenses"))
    operating_profit = to_float(yoy.get("operating_profit"))
    interest = to_float(yoy.get("interest"))
    net_profit = to_float(yoy.get("net_profit"))
    eps = to_float(yoy.get("eps"))

    # Ratios
    ratios = {
        # Solvency & Leverage
        "debt_ratio": total_liabilities / total_assets if total_assets else None,
        "debt_to_equity": (borrowings + other_liabilities) / equity if equity else None,

        # Profitability
        "gross_profit_margin": (net_sales - expenses) / net_sales if net_sales else None,
        "operating_profit_margin": operating_profit / net_sales if net_sales else None,
        "net_profit_margin": net_profit / net_sales if net_sales else None,

        # Returns
        "return_on_assets": net_profit / total_assets if total_assets else None,
        "return_on_equity": net_profit / equity if equity else None,

        # Coverage
        "interest_coverage_ratio": operating_profit / interest if interest else None,

        # Market
        "earnings_per_share": eps,
    }

    FinancialRatio.objects.create(company_name=company_name, ratios=ratios)
    return ratios


STAT_TYPES = [
    "quarter_results",
    "yoy_results",
    "balancesheet",
    "cashflow",
    "ratios",
    "shareholding_pattern_quarterly",
    "shareholding_pattern_yearly",
]


def plot_chart(stat_name, data, company_name):
    """Generate base64 chart from JSON time-series data."""
    if not data:
        return None

    # Larger figure for better resolution
    plt.figure(figsize=(16, 6))  # width 16 inches, height 6 inches

    # Flatten data if nested
    if all(isinstance(v, (int, float)) or str(v).replace(".", "").replace(",", "").replace("%","").isdigit() for v in data.values()):
        periods = list(data.keys())
        values = [to_float(v) for v in data.values()]
        plt.plot(periods, values, marker="o", linewidth=2, label=stat_name)
    else:
        for sub_stat, sub_data in data.items():
            if not isinstance(sub_data, dict):
                continue
            periods = list(sub_data.keys())
            values = [to_float(v) for v in sub_data.values()]
            plt.plot(periods, values, marker="o", linewidth=2, label=sub_stat)

    plt.title(f"{stat_name} Trend - {company_name}", fontsize=16)
    plt.xlabel("Date", fontsize=12)
    plt.ylabel(stat_name, fontsize=12)
    plt.xticks(rotation=45)
    plt.legend()
    plt.grid(True, linestyle="--", alpha=0.6)

    buf = io.BytesIO()
    plt.tight_layout()
    plt.savefig(buf, format="png", dpi=150)  # higher dpi for clarity
    buf.seek(0)
    image_base64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    buf.close()
    plt.close()

    return f"data:image/png;base64,{image_base64}"





def fetch_all_historical_stats_helper(company_name):
    headers = {"X-Api-Key": settings.INDIAN_STOCK_API_KEY}
    url = f"{API_BASE_URL}/historical_stats"
    params = {"stock_name": company_name, "stats": "all"}
    response = requests.get(url, headers=headers, params=params)

    if response.status_code != 200:
        return {"error": f"Failed to fetch historical stats for {company_name}"}

    all_stats = response.json()  # full dict like { "Sales": {...}, "Expenses": {...}, ... }
    results = {}

    for stat_name, stat_data in all_stats.items():
        # Only handle dict-shaped data
        if not isinstance(stat_data, dict):
            continue

        # Convert all nested numeric values safely
        def convert_nested(data):
            if isinstance(data, dict):
                return {k: convert_nested(v) for k, v in data.items()}
            else:
                return to_float(data)

        cleaned_data = convert_nested(stat_data)

        # Store in DB (one row per stat_name)
        HistoricalStat.objects.update_or_create(
            company_name=company_name,
            stat_name=stat_name,
            defaults={"data": cleaned_data},
        )

        # Generate chart from cleaned data
        chart = plot_chart(stat_name, cleaned_data, company_name)

        results[stat_name] = {
            "data": cleaned_data,
            "chart": chart,
        }

    return results



# -----------------------------
# Optimized Company Report View
# -----------------------------

@csrf_exempt
def company_report(request):
    company_name = request.GET.get("company_name")
    if not company_name:
        return JsonResponse({"error": "company_name param is required"}, status=400)

    headers = {"x-api-key": settings.INDIAN_STOCK_API_KEY}
    statements = {}

    # Fetch statements in parallel
    def fetch_statement(stat):
        try:
            record = FinancialStatement.objects.get(company_name=company_name, stats_type=stat)
            return stat, record.response_data
        except FinancialStatement.DoesNotExist:
            params = {"stock_name": company_name, "stats": stat}
            response = requests.get(f"{API_BASE_URL}/statement", headers=headers, params=params)
            if response.status_code == 200:
                data = response.json()
                FinancialStatement.objects.create(
                    company_name=company_name, stats_type=stat, response_data=data
                )
                return stat, data
            return stat, {"error": f"Failed to fetch {stat}"}

    with concurrent.futures.ThreadPoolExecutor() as executor:
        results = executor.map(fetch_statement, ["balancesheet", "yoy_results", "quarter_results", "cashflow"])
        for stat, data in results:
            statements[stat] = data

    # Calculate ratios
    ratios = calculate_ratios_helper(company_name)
    ratios_display = {k.replace("_", " ").capitalize(): v for k, v in ratios.items()}

    # Historical price data
    price_chart = None
    try:
        url = f"{API_BASE_URL}/historical_data"
        params = {"stock_name": company_name, "period": "1m", "filter": "price"}
        response = requests.get(url, headers={"X-Api-Key": settings.INDIAN_STOCK_API_KEY}, params=params)
        if response.status_code == 200:
            data = response.json()
            values = data.get("datasets", [])[0].get("values", [])
            if values:
                dates = [v[0] for v in values]
                prices = [float(v[1]) for v in values]

                plt.figure(figsize=(10, 5))
                plt.plot(dates, prices, color="blue", linewidth=2)
                plt.title(f"Price Trend - {company_name} (1M)", fontsize=14)
                plt.xlabel("Date")
                plt.ylabel("Price (INR)")
                plt.xticks(rotation=45)
                plt.grid(True, linestyle="--", alpha=0.6)

                buf = io.BytesIO()
                plt.tight_layout()
                plt.savefig(buf, format="png")
                buf.seek(0)
                price_chart = f"data:image/png;base64,{base64.b64encode(buf.getvalue()).decode('utf-8')}"
                buf.close()
                plt.close()
    except Exception:
        price_chart = None

    # ✅ Historical stats (one API call with stat=all)
    historical_stats = fetch_all_historical_stats_helper(company_name)

    # Render template
    context = {
        "company_name": company_name,
        "statements": statements,
        "ratios": ratios_display,
        "price_chart": price_chart,
        "historical_stats": historical_stats,
    }
    return render(request, "company_report.html", context)