from django.urls import path

from ..views.products import (
    ProductIssueListView,
    ProductIssueWithStatusListView,
    ProductCountsView,
    ProductIssuesOrderingView,
)


urlpatterns = [
    path(
        "<uuid:product_uid>/issues/",
        ProductIssueListView.as_view(),
        name="product-isses",
    ),
    path(
        "<uuid:product_uid>/issues/order/",
        ProductIssuesOrderingView.as_view(),
        name="product-issue-with-status",
    ),
    path(
        "<uuid:product_uid>/issues/<slug:status>/",
        ProductIssueWithStatusListView.as_view(),
        name="product-issue-with-status",
    ),
    path(
        "<uuid:product_uid>/counts/", ProductCountsView.as_view(), name="product-counts"
    ),
]
