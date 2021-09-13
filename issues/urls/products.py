from django.urls import path

from ..views.products import ProductIssueListView, ProductIssueWithStatusListView


urlpatterns = [
    path('<uuid:product_uid>/issues/', ProductIssueListView.as_view(), name='product-isses'),
    path('<uuid:product_uid>/issues/<slug:status>/',
         ProductIssueWithStatusListView.as_view(),
         name='product-issue-with-status'),

]
