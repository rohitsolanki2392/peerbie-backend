import os.path

from django.contrib import admin
from django import forms, template

from PIL import Image
from .models import Upload, Gallery, GalleryItem, StockImage
from posts.models import PostAttachment
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from django.core.exceptions import PermissionDenied
from django.contrib.admin import helpers
from django.contrib.admin.utils import get_deleted_objects, model_ngettext
from django.db import router
from django.shortcuts import render
from django.utils.encoding import force_text
from django.utils.translation import ugettext, ugettext as _
from django.contrib.contenttypes.models import ContentType

from utils.datastructures.hashpath import HashPathStorage


csrf_protect_m = method_decorator(csrf_protect)


def delete_selected_uploads(modeladmin, request, queryset):
    """
    Default action which deletes the selected objects.

    This action first displays a confirmation page whichs shows all the
    deleteable objects, or, if the user has no permission one of the related
    childs (foreignkeys), a "permission denied" message.

    Next, it delets all selected objects and redirects back to the change list.
    """
    msgs = []
    exclude = []
    for upload in queryset:
        # Checking for upload used as single image of an Offer
        attachments = PostAttachment.objects.filter(upload=upload)
        for attachment in attachments:
            if attachment.offer.offerattachment_set.count() == 1:
                msg = (
                    upload.uid
                    + " cannot be deleted since it is the only image for Offer "
                    + attachment.offer.product_name
                )
                msgs.append(msg)
                exclude.append(upload.id)
                break
        # # Checking for upload used as single image of an Event
        # attachments = EventAttachment.objects.filter(upload=upload)
        # for attachment in attachments:
        #     if attachment.event.eventattachment_set.count() == 1:
        #         msg = upload.uid + " cannot be deleted since it is the only image for Event " + attachment.event.name
        #         msgs.append(msg)
        #         exclude.append(upload.id)
        #         break

    queryset = queryset.exclude(id__in=exclude)

    opts = modeladmin.model._meta
    app_label = opts.app_label

    # Check that the user has delete permission for the actual model
    if not modeladmin.has_delete_permission(request):
        raise PermissionDenied

    using = router.db_for_write(modeladmin.model)

    # Populate deletable_objects, a data structure of all related objects that
    # will also be deleted.
    deletable_objects, perms_needed, protected = get_deleted_objects(
        queryset, opts, request.user, modeladmin.admin_site, using
    )

    # The user has already confirmed the deletion.
    # Do the deletion and return a None to display the change list view again.

    if request.POST.get("post"):
        if perms_needed:
            raise PermissionDenied
        n = queryset.count()
        if n:
            for obj in queryset:
                obj_display = force_text(obj)
                modeladmin.log_deletion(request, obj, obj_display)
            queryset.delete()
            modeladmin.message_user(
                request,
                _("Successfully deleted %(count)d %(items)s.")
                % {"count": n, "items": model_ngettext(modeladmin.opts, n)},
            )
        # Return None to display the change list page again.
        return None

    if len(queryset) == 1:
        objects_name = force_text(opts.verbose_name)
    else:
        objects_name = force_text(opts.verbose_name_plural)

    if perms_needed or protected:
        title = _("Cannot delete %(name)s") % {"name": objects_name}
    else:
        title = _(" ")

    context = {
        "msgs": msgs,
        "title": title,
        "objects_name": objects_name,
        "deletable_objects": [deletable_objects],
        "queryset": queryset,
        "perms_lacking": perms_needed,
        "protected": protected,
        "opts": opts,
        "root_path": modeladmin.admin_site.root_path,
        "app_label": app_label,
        "action_checkbox_name": helpers.ACTION_CHECKBOX_NAME,
    }

    # Display the confirmation page
    return render(
        modeladmin.delete_selected_confirmation_template
        or [
            "admin/%s/%s/delete_selected_confirmation_override.html"
            % (app_label, opts.object_name.lower()),
            "admin/%s/delete_selected_confirmation_override.html" % app_label,
            "admin/delete_selected_confirmation_override.html",
        ],
        context,
        context_instance=template.RequestContext(request),
    )


delete_selected_uploads.short_description = ugettext(
    "Delete selected %(verbose_name_plural)s"
)


class UploadAdminForm(forms.ModelForm):
    payload = forms.FileField()

    class Meta:
        model = Upload
        exclude = ["uid", "path", "thumbnail"]

    def save(self, commit=False):
        """Override to perform the hashing"""
        # normal processing
        instance = super(UploadAdminForm, self).save(commit)

        # added processing
        if not instance.path:
            payload = self.files["payload"]
            instance = Upload.create_from_file(payload, instance.owner)
            # storage = HashPathStorage()
            #
            #
            # image = Image.open(payload)
            # instance.sizes = '''{"width": %d, "height": %d}''' % (image.size[0], image.size[1])
            # instance.path = storage.save(instance.uid, self.cleaned_data['payload'])
            # instance.uid = os.path.basename(instance.path)
            #
            # instance.thumbnail = instance.path
            # update_instance = Upload.objects.filter(uid=instance.uid, owner=instance.owner)
            # if update_instance:
            #     instance = update_instance[0]

        return instance


class UploadAdmin(admin.ModelAdmin):
    search_fields = ["uid", "owner__username"]
    list_display = ["uid", "owner", "created"]
    raw_id_fields = ["owner"]
    actions = [delete_selected_uploads]
    form = UploadAdminForm

    def get_actions(self, request):
        actions = super(UploadAdmin, self).get_actions(request)
        if "delete_selected" in actions:
            del actions["delete_selected"]
        return actions


class GalleryItemInline(admin.TabularInline):
    verbose_name = "Gallery Item"
    verbose_name_plural = "Gallery Items"
    extra = 1
    model = GalleryItem
    raw_id_fields = ["image"]


class GalleryAdmin(admin.ModelAdmin):
    search_fields = ["uid", "title"]
    list_display = ["uid", "title"]
    raw_id_fields = ["content_type"]
    inlines = [GalleryItemInline]


class StockImageForm(forms.ModelForm):
    upload_image = forms.FileField(required=False)

    class Meta:
        fields = "__all__"
        model = StockImage


class StockImageAdmin(admin.ModelAdmin):
    search_fields = ["description"]
    list_display = ["uid", "description", "img_type", "created"]
    raw_id_fields = ["upload"]

    form = StockImageForm

    def img_type(self, obj):
        return dict(StockImage.Types.as_user_friendly())[int(obj.type)]

    def save_model(self, request, obj, form, change):
        if form.cleaned_data.get("upload_image", False):
            payload = form.cleaned_data["upload_image"]
            upload = Upload.create_from_file(payload, request.user)
            obj.upload = upload
        obj.save()


admin.site.register(Upload, UploadAdmin)
admin.site.register(Gallery, GalleryAdmin)
admin.site.register(ContentType)
admin.site.register(StockImage, StockImageAdmin)
