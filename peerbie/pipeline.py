from django.contrib.auth.models import User

def load_user(backend, uid, details=None, is_new=None, *args, **kwargs):
    user = kwargs.get("user")
    if not user:
    	return {"user": User.objects.filter(username=details["username"]).first()}
    return {"user": user}
