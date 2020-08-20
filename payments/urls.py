# payments/urls.py
from django.urls import path

from .views import stripe_payments as views

app_name = 'payments'

urlpatterns = [
    # path('success/', views.payment_success, name='payment_success'),
    # path('cancel/', views.payment_cancel, name='payment_cancel'),
    path('', views.PaymentView.as_view(), name='payment_home'),
    path('validate/', views.PaymentValidateView.as_view(), name='payment_validate'),
    # path('networks_list/', views.PaymentHome.as_view(), name='payment_home'),
    # path('<uuid:network_uid>/', views.SelectPlanView.as_view(), name='select_plan'),
    # path('webhook/', views.webhook, name='webhook'),  # new

]
