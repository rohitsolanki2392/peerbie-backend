from django import forms
from django.utils.translation import ugettext as _
from folders.models import Folder

# from django.contrib.contenttypes.models import ContentType
from networks.models import Network


class FolderForm(forms.Form):

    name = forms.CharField(required=True)
    network = forms.CharField(required=False)
    collaboration = forms.BooleanField(initial=False, required=False)
    visible = forms.BooleanField(initial=True, required=False)
    description = forms.CharField(required=False)
    repeat_cycle = forms.ChoiceField(
        choices=Folder.RepeatCycles.as_user_friendly_slugs(),
        initial=Folder.RepeatCycles.NONE.value,
        required=False,
    )
    one_off = forms.DateTimeField(required=False)
    archived = forms.BooleanField(initial=True, required=False)
    status_post = forms.BooleanField(initial=True, required=False)

    FIELD_NAME_MAP = {
        "name": "name",
        "network": "network",
        "collaboration": "collaboration",
        "visible": "visible",
        "description": "description",
        "repeat_cycle": "repeat_cycle",
        "one_off": "one_off",
        "archived": "archived",
        "status_post": "status_post",
    }

    def _load_initial(self):
        """Extract data from the instance into a dictionary"""
        for field_name, initial_name in self.FIELD_NAME_MAP.items():
            self.initial[initial_name] = getattr(self.instance, field_name)

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop("instance", None)

        # Do the normal initialization
        super(FolderForm, self).__init__(*args, **kwargs)

        # Prepopulate if the user passes an instance
        if self.instance is not None:
            self._load_initial()

    def remove_empty_fields(self, cleaned_data):
        """
        Remove fields that aren't required, so we don't get empty strings
        where we should get other defaults.
        """
        crap = []
        for field_name in cleaned_data:
            required = field_name in self.fields and self.fields[field_name].required

            if (field_name not in self.data) and (not required):
                crap.append(field_name)

        for field_name in crap:
            del cleaned_data[field_name]

        return cleaned_data

    def clean(self):
        """
        Override.
        """
        # Pre-load cleaned data from initial, then get the new values
        cleaned_data = super(FolderForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)

        if "repeat_cycle" in cleaned_data:
            cleaned_data["repeat_cycle"] = Folder.RepeatCycles.from_slug(
                cleaned_data["repeat_cycle"]
            )

        return cleaned_data

    def copy_values(self, post):
        """
        Iterate over all the fields and decide what to copy from where
        """
        for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
            # Copy over values from cleaned_data if present
            if cleaned_name in self.cleaned_data:
                value = self.cleaned_data[cleaned_name]
                setattr(post, field_name, value)
            # If initial is defined, reuse that value
            elif cleaned_name in self.initial:
                value = self.initial[cleaned_name]
                setattr(post, field_name, value)
            # Worst case situation, just use the default
            elif cleaned_name in self.fields:
                value = self.fields[cleaned_name].initial
                setattr(post, field_name, value)

    def clean_network(self):
        """Sets the network from a uid sent by the app"""
        network = self.cleaned_data.get("network", None)

        if network:
            if not Network.objects.filter(uid=network).exists():
                raise forms.ValidationError(_("Invalid Network"))
            else:
                return Network.objects.get(uid=network)
        return None

    def save(self):
        # If there's a previous instance, reuse that
        if self.instance:
            folder = self.instance
        else:
            folder = Folder()
        self.copy_values(folder)
        return folder
