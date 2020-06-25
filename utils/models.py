from django.conf import settings
from django.contrib.auth.models import User
# Create your models here.

def get_system_user():
    """Returns a default, system-wide, users that can be used to group/add
    stuff that is produced by the system.
    """

    name = getattr(settings, 'SYSTEM_USER', 'system')
    return User.objects.get(username=name)