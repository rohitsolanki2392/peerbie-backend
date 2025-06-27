from django import forms
from manageable_apps.models import (
    AppTemplate,
    CFReport,
    CustomAppAttachment,
    Management,
    CustomApp,
    TableItem,
    AppTemplateDepartment,
    AppTemplateIndustry,
)
from django.contrib.contenttypes.models import ContentType
from django.contrib.postgres.forms import SimpleArrayField, JSONField
from django.core.exceptions import ValidationError
from django.contrib.auth.models import User
from django.utils import translation

from uploads.fields import MultipleUploadField
from uploads.models import Gallery, GalleryItem, Upload, Video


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
    industry = forms.CharField(required=False)

    class Meta:
        model = CustomApp
        exclude = ["uid"]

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
        data = self.cleaned_data["icon"]
        if data:
            data = Upload.objects.filter(uid=data).first()
        return data

    def clean_industry(self):
        data = self.cleaned_data["industry"]
        current_language = translation.get_language()
        if data:
            with translation.override(current_language):
                data = AppTemplateIndustry.objects.get_or_create(name=data)[0]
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
                raise ValidationError("Invalid assignee sent.")
            cleaned_data["assignee"] = User.objects.get(profile__uid=assignee)
        if user:
            if not User.objects.filter(profile__uid=user).exists():
                raise ValidationError("Invalid username sent.")
            cleaned_data["user"] = User.objects.get(profile__uid=user)
        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)
        return cleaned_data

    def save_m2m_relations(self, instance, user):
        "This method needs to be called after the instance has been saved"
        try:
            images = self.data.getlist("images")
        except:
            images = self.data["images"]
        # remove duplication without altering order
        images = [x for i, x in enumerate(images) if x not in images[i + 1 :]]
        # If there's nothing to do, ignore
        if not images:
            return

        if len(images) == 1 and "," in images[0]:
            images = images[0].split(",")
        CustomAppAttachment.objects.filter(app=instance).delete()
        instance.attachments.filter(type=CustomAppAttachment.AttachmentTypes.PHOTO.value).delete()
        content_type = ContentType.objects.get_for_model(instance)
        gallery, created = Gallery.objects.get_or_create(content_type=content_type, content_uid=instance.uid)
        for id in images:
            upload = Upload.objects.filter(uid=id)
            if upload.count() == 1:
                upload = Upload.objects.filter(uid=id)[0]
            else:
                if upload.filter(owner=user).exists():
                    upload = upload.filter(owner=user)
                if not upload:
                    return
                upload = upload[0]
            instance.upload = upload
            if not CustomAppAttachment.objects.filter(app=instance, upload=upload).exists():
                photo = CustomAppAttachment(app=instance, upload=upload)
                photo.type = CustomAppAttachment.AttachmentTypes.PHOTO.value
                photo.save()
                if not GalleryItem.objects.filter(
                    gallery__content_uid=instance.uid,
                    image__uid=upload.uid,
                    image__owner=user,
                ).exists():
                    gallery_item = GalleryItem(gallery=gallery, image=upload)
                    gallery_item.save()

    def save_video(self, instance):
        video_uids = self.data.get("video_uids").split('|')
        CustomAppAttachment.objects.filter(app=instance, type=CustomAppAttachment.AttachmentTypes.VIDEO.value).delete()
        for video_uid in video_uids:
            attachment = CustomAppAttachment(app=instance)
            attachment.video = Video.objects.filter(uid=video_uid).first()
            attachment.type = CustomAppAttachment.AttachmentTypes.VIDEO.value
            attachment.save()

    def save_attachment(self, instance, attachment_type):
        "This method needs to be called after the instance has been saved"
        try:
            attachments = self.data.getlist(attachment_type)
        except:
            attachments = self.data[attachment_type]
        # remove duplication without altering order
        attachments = [x for i, x in enumerate(attachments) if x not in attachments[i + 1 :]]
        # If there's nothing to do, ignore
        if not attachments:
            return
        CustomAppAttachment.objects.filter(app=instance).delete()

        for id in attachments:
            upload = Upload.objects.filter(uid=id)
            if upload.exists():
                upload = Upload.objects.filter(uid=id)[0]
            else:
                if upload.filter(owner=instance.user).exists():
                    upload = upload.filter(owner=instance.user)
                upload = upload[0]
            attachment = CustomAppAttachment(app=instance, upload=upload)
            attachment.type = CustomAppAttachment.AttachmentTypes.from_slug(attachment_type)
            attachment.save()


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


class TemplateForm(forms.ModelForm):
    title = forms.CharField(required=True)
    description = forms.CharField(required=True)
    industry = forms.CharField(required=True)
    department = forms.CharField(required=True)
    public = forms.BooleanField(required=False)
    workflow_view_img = MultipleUploadField(max_uids=1, required=False)
    list_view_img = MultipleUploadField(max_uids=1, required=False)
    board_view_img = MultipleUploadField(max_uids=1, required=False)

    class Meta:
        model = AppTemplate
        exclude = ["uid", "user"]

    def clean_workflow_view_img(self):
        data = self.cleaned_data["workflow_view_img"]
        return data[0]

    def clean_list_view_img(self):
        data = self.cleaned_data["list_view_img"]
        return data[0]

    def clean_board_view_img(self):
        data = self.cleaned_data["board_view_img"]
        return data[0]

    def clean_industry(self):
        data = self.cleaned_data["industry"]
        current_language = translation.get_language()
        if data:
            with translation.override(current_language):
                data = AppTemplateIndustry.objects.get_or_create(name=data)[0]
        return data

    def clean_department(self):
        data = self.cleaned_data["department"]
        current_language = translation.get_language()
        if data:
            with translation.override(current_language):
                data = AppTemplateDepartment.objects.get_or_create(name=data)[0]
        return data


class CFReportForm(forms.ModelForm):
    parameter = forms.CharField(required=True)
    operator = forms.CharField(required=True)
    chart_type = forms.CharField(required=True)
    default_filter = forms.CharField(required=False)

    class Meta:
        model = CFReport
        exclude = ["uid"]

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

    def clean_app(self):
        data = self.cleaned_data.get("app")
        return data

    def clean_operator(self):
        data = self.cleaned_data["operator"]
        return dict([(b, a) for a, b in CFReport.OperatorType.as_user_friendly()])[data.upper()]

    def clean_chart_type(self):
        data = self.cleaned_data["chart_type"]
        return dict([(b, a) for a, b in CFReport.ChartType.as_user_friendly()])[data.upper()]

    def clean(self):
        """
        Override.
        """
        # Pre-load cleaned data from initial, then get the new values
        cleaned_data = super(CFReportForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)
        return cleaned_data
