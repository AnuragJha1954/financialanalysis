from django.db import models

class FinancialStatement(models.Model):
    company_name = models.CharField(max_length=255)
    stats_type = models.CharField(
        max_length=50,
        choices=[
            ("balancesheet", "Balance Sheet"),
            ("yoy_results", "Year on Year Results"),
            ("quarter_results", "Quarter Results"),
            ("cashflow", "Cash Flow"),
        ],
    )
    response_data = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("company_name", "stats_type")

    def __str__(self):
        return f"{self.company_name} - {self.stats_type}"





class FinancialRatio(models.Model):
    company_name = models.CharField(max_length=255)
    ratios = models.JSONField()  # store all ratios as JSON
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Ratios for {self.company_name} ({self.created_at.date()})"




class HistoricalStat(models.Model):
    company_name = models.CharField(max_length=255)
    stat_name = models.CharField(max_length=100)  # e.g., Sales, Expenses, Ratios
    data = models.JSONField()                     # time-series data
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("company_name", "stat_name")

    def __str__(self):
        return f"{self.company_name} - {self.stat_name}"