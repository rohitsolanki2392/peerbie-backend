from django import forms
from manageable_apps.models import AppTemplate, Management, CustomApp, TableItem, AppTemplateDepartment, AppTemplateIndustry
from django.contrib.postgres.forms import SimpleArrayField, JSONField
from django.core.exceptions import ValidationError
from django.contrib.auth.models import User
from django.utils import translation

from uploads.fields import MultipleUploadField
from uploads.models import Upload


class ManagementForm(forms.Form):
    # network = forms.CharField(required=True)
    # user = forms.CharField(required=True)
    title = forms.CharField(required=True)
    description = forms.CharField(required=True)
    channel = forms.CharField(required=False)

    FIELD_NAME_MAP = {
        # 'network_id': 'network',
        # 'user_id': 'user',
        "title": "title",
        "description": "description",
        "channel_id": "channel",
    }

    def _load_initial(self):
        """Extract data from the instance into a dictionary"""
        for field_name, initial_name in self.FIELD_NAME_MAP.items():
            self.initial[initial_name] = getattr(self.instance, field_name)

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop("instance", None)

        # Do the normal initialization
        super(ManagementForm, self).__init__(*args, **kwargs)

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
        cleaned_data = super(ManagementForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)
        return cleaned_data

    def copy_values(self, member):
        """
        Iterate over all the fields and decide what to copy from where
        """

        for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
            # Copy over values from cleaned_data if present
            if cleaned_name in self.cleaned_data:
                value = self.cleaned_data[cleaned_name]
                setattr(member, field_name, value)
            # If initial is defined, reuse that value
            elif cleaned_name in self.initial:
                value = self.initial[cleaned_name]
                setattr(member, field_name, value)
            # Worst case situation, just use the default
            elif cleaned_name in self.fields:
                value = self.fields[cleaned_name].initial
                setattr(member, field_name, value)

    def save(self):
        # If there's a previous instance, reuse that
        if self.instance is not None:
            management = self.instance
        else:
            # Set sensible defaults if this is a newly created network
            management = Management()

        # Save values to the management
        self.copy_values(management)
        return management


class AppForm(forms.ModelForm):
    network = forms.CharField(required=False)
    user = forms.CharField(required=False)
    assignee = forms.CharField(required=False)
    title = forms.CharField(required=False)
    description = forms.CharField(required=False)
    columns = JSONField(required=False)
    parent = forms.CharField(required=False)
    management = forms.CharField(required=False)
    actions = JSONField(required=False)
    states = JSONField(required=False)
    workflow = JSONField(required=False)
    icon = forms.CharField(required=False)
    colour = forms.CharField(required=False)
    form_title = forms.CharField(required=False)
    status = forms.IntegerField(required=False)

    class Meta:
        model = CustomApp
        exclude = ["uid"]
    #
    # def _load_initial(self):
    #     """Extract data from the instance into a dictionary"""
    #     for field_name, initial_name in self.FIELD_NAME_MAP.items():
    #         self.initial[initial_name] = getattr(self.instance, field_name)

    # def __init__(self, *args, **kwargs):
    #     """Initiate the form as if it was a ModelForm"""
    #     self.instance = kwargs.pop("instance", None)
    #
    #     # Do the normal initialization
    #     super(AppForm, self).__init__(*args, **kwargs)
    #
    #     # Prepopulate if the user passes an instance
    #     if self.instance is not None:
    #         self._load_initial()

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

    def clean_icon(self):
        data = self.cleaned_data['icon']
        if data:
            data = Upload.objects.filter(id=data).first()
        return data
        
    def clean(self):
        """
        Override.
        """
        # Pre-load cleaned data from initial, then get the new values
        cleaned_data = super(AppForm, self).clean()
        assignee = cleaned_data.get("assignee")
        user = cleaned_data.get("user")
        if assignee:
            if not User.objects.filter(profile__uid=assignee).exists():
                raise ValidationError(
                    "Invalid assignee sent."
                )
            cleaned_data["assignee"] = User.objects.get(profile__uid=assignee)
        if user:
            if not User.objects.filter(profile__uid=user).exists():
                raise ValidationError(
                    "Invalid username sent."
                )
            cleaned_data["user"] = User.objects.get(profile__uid=user)
        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)
        return cleaned_data

    #     """
    #     Iterate over all the fields and decide what to copy from where
    #     """
    #
    #     for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
    #         # Copy over values from cleaned_data if present
    #         if cleaned_name in self.cleaned_data:
    #             value = self.cleaned_data[cleaned_name]
    #             setattr(member, field_name, value)
    #         # If initial is defined, reuse that value
    #         elif cleaned_name in self.initial:
    #             value = self.initial[cleaned_name]
    #             setattr(member, field_name, value)
    #         # Worst case situation, just use the default
    #         elif cleaned_name in self.fields:
    #             value = self.fields[cleaned_name].initial
    #             setattr(member, field_name, value)

    # def save(self):
    #     # If there's a previous instance, reuse that
    #     if self.instance is not None:
    #         app = self.instance
    #     else:
    #         # Set sensible defaults if this is a newly created network
    #         app = CustomApp()
    #
    #     # Save values to the management
    #     self.copy_values(app)
    #     return app


class TableItemForm(forms.ModelForm):
    user = forms.CharField(required=False)
    app = forms.CharField(required=False)
    data = JSONField(required=True)
    # action = JSONField(required=False)
    state = JSONField(required=False)
    actions = JSONField(required=False)


    class Meta:
        model = TableItem
        exclude = ["uid", "action"]

    # FIELD_NAME_MAP = {
    #     "app_id": "app",
    #     "user_id": "user",
    #     "data": "data",
    # }

    # def _load_initial(self):
    #     """Extract data from the instance into a dictionary"""
    #     for field_name, initial_name in self.FIELD_NAME_MAP.items():
    #         self.initial[initial_name] = getattr(self.instance, field_name)
    #
    # def __init__(self, *args, **kwargs):
    #     """Initiate the form as if it was a ModelForm"""
    #     self.instance = kwargs.pop("instance", None)
    #
    #     # Do the normal initialization
    #     super(TableItemForm, self).__init__(*args, **kwargs)
    #
    #     # Prepopulate if the user passes an instance
    #     if self.instance is not None:
    #         self._load_initial()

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
        cleaned_data = super(TableItemForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)
        return cleaned_data

    # def copy_values(self, member):
    #     """
    #     Iterate over all the fields and decide what to copy from where
    #     """
    #
    #     for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
    #         # Copy over values from cleaned_data if present
    #         if cleaned_name in self.cleaned_data:
    #             value = self.cleaned_data[cleaned_name]
    #             setattr(member, field_name, value)
    #         # If initial is defined, reuse that value
    #         elif cleaned_name in self.initial:
    #             value = self.initial[cleaned_name]
    #             setattr(member, field_name, value)
    #         # Worst case situation, just use the default
    #         elif cleaned_name in self.fields:
    #             value = self.fields[cleaned_name].initial
    #             setattr(member, field_name, value)

    # def save(self):
    #     # If there's a previous instance, reuse that
    #     if self.instance is not None:
    #         table_item = self.instance
    #     else:
    #         # Set sensible defaults if this is a newly created network
    #         table_item = TableItem()
    #
    #     # Save values to the management
    #     self.copy_values(table_item)
    #     return table_item


class TemplateForm(forms.ModelForm):
    title = forms.CharField(required=True)
    description = forms.CharField(required=True)
    industry = forms.CharField(required=True)
    department = forms.CharField(required=True)
    icon = forms.CharField(required=False)
    colour = forms.CharField(required=False)
    public = forms.BooleanField(required=False)
    workflow_view_img = MultipleUploadField(max_uids=1, required=False)
    list_view_img = MultipleUploadField(max_uids=1, required=False)
    board_view_img = MultipleUploadField(max_uids=1, required=False)

    class Meta: 
        model = AppTemplate
        exclude = ["uid", "user"]


    def clean_workflow_view_img(self):
        data = self.cleaned_data['workflow_view_img']
        return data[0]
    
    def clean_list_view_img(self):
        data = self.cleaned_data['list_view_img']
        return data[0]
    
    def clean_board_view_img(self):
        data = self.cleaned_data['board_view_img']
        return data[0]
    
    def clean_industry(self):
        data = self.cleaned_data['industry']
        current_language = translation.get_language()
        if data:
            with translation.override(current_language):
                data = AppTemplateIndustry.objects.get_or_create(name=data)[0]
        return data

    def clean_department(self):
        data = self.cleaned_data['department']
        current_language = translation.get_language()
        if data:
            with translation.override(current_language):
                data = AppTemplateDepartment.objects.get_or_create(name=data)[0]
        return data
    
    def clean_icon(self):
        data = self.cleaned_data['icon']
        if data:
            data = Upload.objects.filter(id=data).first()
        return data