from django.contrib.auth.models import User
from django.contrib.auth import login, logout

from social_core.exceptions import AuthAlreadyAssociated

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



def social_user(backend, uid, user=None, *args, **kwargs):
    provider = backend.name
    social = backend.strategy.storage.user.get_social_auth(provider, uid)
    if social:
        if user and social.user != user:
            logout(backend.strategy.request)
            login(backend.strategy.request, social.user, provider)
            user = social.user
        elif not user:
            user = social.user
    return {'social': social,
            'user': user,
            'is_new': user is None,
            'new_association': social is None}