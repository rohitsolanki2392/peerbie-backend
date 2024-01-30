from django.conf.urls import url

# from views import CacheInvalidationView
from utils.cache.views import CacheInvalidationView

urlpatterns = [
    url(
        r"^(?P<app>\w+)/(?P<model>\w+)/(?P<pk>\w+)/$",
        CacheInvalidationView.as_view(),
        name="cache-invalidate",
    ),
]
