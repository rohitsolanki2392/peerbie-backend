from django.urls import path

from ..views.customers import (
    CustomerDetailView,
    CustomerSubTasksView,
    CustomersOrderView,
)

from generic.views.likes import LikeForCustomerListView
from generic.views.comments import CommentForCustomerListView
from generic.views.flags import FlagForCustomerListView
from generic.views.reminders import ReminderForCustomerListView

urlpatterns = [
    path("order/", CustomersOrderView.as_view(), name="customer-order"),
    path("<uuid:customer_uid>/", CustomerDetailView.as_view(), name="customer-detail"),
    path(
        "<uuid:content_pk>/likes/",
        LikeForCustomerListView.as_view(),
        name="customer-likes-root",
    ),
    path(
        "<uuid:content_pk>/comments/",
        CommentForCustomerListView.as_view(),
        name="customer-comments-root",
    ),
    path(
        "<uuid:content_pk>/flags/",
        FlagForCustomerListView.as_view(),
        name="customer-flags-root",
    ),
    path(
        "<uuid:content_pk>/reminders/",
        ReminderForCustomerListView.as_view(),
        name="customer-reminders-root",
    ),
    path(
        "<uuid:customer_uid>/sub_tasks/",
        CustomerSubTasksView.as_view(),
        name="customer-sub-tasks",
    ),
]
