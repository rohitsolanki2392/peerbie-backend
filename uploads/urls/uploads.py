from django.urls import path

from ..views.uploads import UploadListView, UploadDetailView, UploadMineListView, StockImageListView

urlpatterns = [
    path('', UploadListView.as_view(), name='uploads-root'),
    path('mine/', UploadMineListView.as_view(), name='uploads-gallery-root'),
    path('stock-images/', StockImageListView.as_view(), name='stock-image-root'),
    path('<str:uid>/', UploadDetailView.as_view(), name='uploads-detail'),
]
