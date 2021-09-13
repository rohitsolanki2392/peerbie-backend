from ..views.sso import DomainViewSet, NetworkSSOConfigViewSet
from rest_framework.routers import DefaultRouter

router = DefaultRouter()
router.register(r'domains', DomainViewSet, basename='network-domain')
router.register(r'sso-configs', NetworkSSOConfigViewSet, basename='network-sso-config')

urlpatterns = router.urls