# from django.contrib.auth.decorators import login_required, user_passes_test
# from api.exceptions import ErrorCredentials, ErrorAccessLevel
# from users.models import Profile
from django.contrib.auth.models import Group
from django.http import HttpResponseRedirect


def network_edit_required(view_func):
    def wrapper(view, *args, **kwargs):
        if view.user.is_authenticated:
            if (
                (view.user.is_superuser or view.user.is_staff)
                or view.user.is_active
                and view.user in Group.objects.get(name="Staff").user_set.all()
            ):
                return view_func(view, *args, **kwargs)
            else:
                return HttpResponseRedirect(
                    "/accounts/login/?next=%s" % view.get_full_path()
                )
        else:
            return HttpResponseRedirect(
                "/accounts/login/?next=%s" % view.get_full_path()
            )

    return wrapper
