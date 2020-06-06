from django.urls import reverse

def admin_url_for_object(object, wrap_in_tag=False):
    """
    Returns the Admin URL for editing any Django object
    """

    url = reverse('admin:%s_%s_change' % (object._meta.app_label,
                                          object._meta.model_name), args=[object.pk])

    # If the user wants the object wrapped in a link tag
    if wrap_in_tag:
        result = u'<a href="%s">%s</a>' % (url, object.__unicode__())
    else:
        result = url

    return result