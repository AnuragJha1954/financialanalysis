from django.urls import path
from .views import company_report

urlpatterns = [
     path("company-report/", company_report, name="company_report"),
]
 