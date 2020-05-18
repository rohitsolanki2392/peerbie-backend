"""Defines all the api urls."""

from django.urls import include, path


urlpatterns = [

    # path('token/', JWTTokenObtainPairSerializer.as_view(),
    #      name='token_obtain_pair'),
    path('users/', include('users.urls')),


]
