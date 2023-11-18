from django.contrib.auth.models import User
from django.conf import settings
from django.shortcuts import redirect
from uploads.models import Upload


def load_user(backend, uid, details=None, is_new=None, *args, **kwargs):
    user = kwargs.get("user")
    if not user:
        return {"user": User.objects.filter(username=details["username"]).first()}
    return {"user": user}


def save_avatar(backend, user, response, is_new=False, *args, **kwargs):
    from users.models import Profile
    # if is_new and response.get('picture'):
    upload = Upload.create_from_url(response.get('picture'), owner=user)
    profile = Profile.objects.get(user=user)
    profile.images.add(upload)


def handle_auth_error(strategy, request, backend, details, response=None, *args, **kwargs):
    if response is None:
        # Authentication failed, redirect to error page or specific URL
        return redirect(settings.SOCIAL_AUTH_LOGIN_ERROR_URL)  # Replace 'error_page_url' with your error page URL