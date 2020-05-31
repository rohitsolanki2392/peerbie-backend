from django.utils.translation import ugettext as _
from django.core.exceptions import ValidationError
from django.forms import Field, SelectMultiple, MultipleHiddenInput

from uploads.models import Upload


class MultipleUIDField(Field):
    """Expects a list of comma separated UIDs of the specified Model.
    Normalizes to instances of the 'model' paremeter"""
    widget = SelectMultiple
    hidden_widget = MultipleHiddenInput

    default_error_messages = {
        'invalid_uid': _(u'The specified UID "%s" is not one of the available choices.'),
        'too_many_uids': _(u'This field supports a maximum of %d UIDs.'),
    }

    def __init__(self, model, max_uids=1, ignore_not_found=False, *args, **kwargs):
        super(MultipleUIDField, self).__init__(*args, **kwargs)
        self.model = model
        self.max_uids = max_uids
        self.ignore_not_found = ignore_not_found

    def to_python(self, value):
        if not value:
            return []
        return value

    def clean(self, value):
        """Splits the text and checks each individual value exists"""
        value = self.to_python(value)

        # Process the UIDs to make sure:
        # 1) We remove empty strings
        # 2) We strip UIDs of blank characters
        # 3) We remove duplicates
        uids = []
        for uid in value:
            uid = uid.strip()
            if len(uid) and (uid not in uids):
                uids.append(uid)

        # check if the field is required and empty
        if self.required and (not len(uids)):
            raise ValidationError(self.error_messages['required'])

        # make sure we don't exceed the maximum amout of uids
        if self.max_uids < len(uids):
            raise ValidationError(self.error_messages['too_many_uids'] % self.max_uids)

        # retrieve the list
        objs = self.model.objects.filter(uid__in=uids)

        # make sure we've got them all
        if not self.ignore_not_found and (len(uids) > len(objs)):
            raise ValidationError(self.error_messages['invalid_uid'] % uid)

        # Return the objects in the same order they were listed
        sorted_objs = []
        for uid in uids:
            for obj in objs:
                if obj.uid == uid:
                    sorted_objs.append(obj)

        return sorted_objs


class MultipleUploadField(MultipleUIDField):
    def __init__(self, *args, **kwargs):
        super(MultipleUploadField, self).__init__(Upload, *args, **kwargs)
