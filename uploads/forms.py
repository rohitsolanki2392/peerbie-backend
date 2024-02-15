from django import forms
from django.utils.translation import ugettext as _
from django.core.exceptions import ValidationError

from uploads.models import Upload, GalleryItem

# from fields import MultipleUploadField


class UploadForm(forms.Form):
    payload = forms.FileField()

    def save(self, owner):
        upload = Upload.create_from_file(self.cleaned_data["payload"], owner)
        return upload


class GalleryItemForm(forms.Form):
    uploadUid = forms.CharField(max_length=50)
    caption = forms.CharField(max_length=120, required=False)

    def clean_uploadUid(self):
        uploaduid = self.cleaned_data["uploadUid"]
        if uploaduid and not Upload.objects.filter(uid=uploaduid).exists():
            raise ValidationError(
                _('The specified UID "%s" is not one of the available choices.')
                % uploaduid
            )
        return uploaduid

    def save(self, gallery):
        caption = self.cleaned_data["caption"]
        uploaduid = self.cleaned_data["uploadUid"]

        upload = Upload.objects.filter(uid=uploaduid)[0]

        gallery_item = GalleryItem(gallery=gallery)
        gallery_item.caption = caption
        gallery_item.image = upload
        gallery_item.save()
        return gallery_item
