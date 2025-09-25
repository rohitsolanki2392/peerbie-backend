# payments/urls.py
from django.urls import path

from .views import stripe_payments as views

app_name = "payments"

urlpatterns = [
    # path('success/', views.payment_success, name='payment_success'),
    # path('cancel/', views.payment_cancel, name='payment_cancel'),
    # path('', views.PaymentView.as_view(), name='payment_home'),
    path("subscriptions/", views.SubscriptionViews.as_view(), name="subscriptions"),
    path("coupons/", views.CouponValidateView.as_view(), name="coupons"),
    path(
        "network_plans/<uuid:uid>/invoices/add_manual/",
        views.ManualInvoiceCreateView.as_view(),
        name="create_manual_invoice",
    ),
    path(
        "network_plans/<uuid:uid>/invoices/add/",
        views.InvoiceCreateView.as_view(),
        name="create_stripe_invoice",
    ),
    path(
        "network_plans/<uuid:uid>/invoices/",
        views.InvoiceListView.as_view(),
        name="subscriptions_invoice",
    ),
    # path('subscriptions/users/', views.IndividualSubscriptionViews.as_view(), name='user_subscriptions'),
    path(
        "subscriptions/trial/",
        views.SubscriptionTrialView.as_view(),
        name="subscriptions_trial",
    ),
    # path('test/', views.PaymentHome.as_view(), name='test'),
    path("validate/", views.PaymentValidateView.as_view(), name="payment_validate"),
    path("customer/", views.StripeCustomerView.as_view(), name="stripe_customer"),
    path(
        "transactions/", views.TransactionsListView.as_view(), name="user_transactions"
    ),
    path(
        "transactions/active/",
        views.ActiveTransactions.as_view(),
        name="user_transactions",
    ),
    # path('networks_list/', views.PaymentHome.as_view(), name='payment_home'),
    # path('<uuid:network_uid>/', views.SelectPlanView.as_view(), name='select_plan'),
    path("webhook/", views.webhook, name="webhook"),  # new
    path("webhook/invoice/", views.invoice_webhook, name="webhook_invoice"),  # new
    path(
            'download_invoice_pdf/<str:subscription_id>/',
            views.download_invoice_pdf,
            name='download_invoice_pdf'
        ),
]

# urlpatterns_internal = ([
#     path('network_plans/<uuid:uid>/invoices/add/', views.InvoiceCreateView.as_view(), name='create_stripe_invoice'),
#     path('network_plans/<uuid:uid>/invoices/', views.InvoiceListView.as_view(), name='subscriptions_invoice'),
#     path('subscriptions/users/', views.IndividualSubscriptionViews.as_view(), name='user_subscriptions'),
#     path('subscriptions/trial/', views.SubscriptionTrialView.as_view(), name='subscriptions_trial'),
# ], "payment_internal")

# urlpatterns = urlpatterns + [path('', include(urlpatterns_internal)),