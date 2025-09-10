from django.urls import path
from . import views

urlpatterns = [
    path('dashboard/', views.stock_dashboard, name='company_dashboard'),
]
