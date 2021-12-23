from django import forms
from network_settings.models import Department


class DepartmentForm(forms.Form):
    name = forms.CharField(required=True, max_length=100, label='Name')
    # abbreviation = forms.CharField(required=True, max_length=10, label='Abbreviation')

    FIELD_NAME_MAP = {
        'name': 'name',
        'abbreviation': 'abbreviation'}

    def _load_initial(self):
        """Extract data from the instance into a dictionary"""
        for field_name, initial_name in self.FIELD_NAME_MAP.items():
            self.initial[initial_name] = getattr(self.instance, field_name)

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop('instance', None)

        # Do the normal initialization
        super(DepartmentForm, self).__init__(*args, **kwargs)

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
        cleaned_data = super(DepartmentForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)
        return cleaned_data

    def copy_values(self, department):
        """
        Iterate over all the fields and decide what to copy from where
        """

        for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
            # Copy over values from cleaned_data if present
            if cleaned_name in self.cleaned_data:
                value = self.cleaned_data[cleaned_name]
                setattr(department, field_name, value)
            # If initial is defined, reuse that value
            elif cleaned_name in self.initial:
                value = self.initial[cleaned_name]
                setattr(department, field_name, value)
            # Worst case situation, just use the default
            elif cleaned_name in self.fields:
                value = self.fields[cleaned_name].initial
                setattr(department, field_name, value)

    def save(self):
        # If there's a previous instance, reuse that
        if self.instance is not None:
            department = self.instance
        else:
            department = Department()
        self.copy_values(department)
        return department
