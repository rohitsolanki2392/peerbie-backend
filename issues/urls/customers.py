from django.urls import path

from ..views.customers import CustomerDetailView

from generic.views.likes import LikeForCustomerListView
from generic.views.comments import CommentForCustomerListView
from generic.views.flags import FlagForCustomerListView

urlpatterns = [
    path('<uuid:customer_uid>/', CustomerDetailView.as_view(), name='customer-detail'),
    path('<uuid:content_pk>/likes/', LikeForCustomerListView.as_view(), name='customer-likes-root'),
    path('<uuid:content_pk>/comments/', CommentForCustomerListView.as_view(), name='customer-comments-root'),
    path('<uuid:content_pk>/flags/', FlagForCustomerListView.as_view(), name='customer-flags-root'),
]
