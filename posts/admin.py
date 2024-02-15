from django.contrib import admin
from posts.models import Post, PostAttachment, Category

# from django import forms
# from utils.forms.widgets.location import LocationFormField
from networks.models import Network
from networks.filters import Created, Modified


# class PostForm(forms.ModelForm):
#     # point = LocationFormField()

#     class Meta:
#         fields = "__all__"
#         model = Post


class PostAdmin(admin.ModelAdmin):
    search_fields = ("title", "body", "author__username", "network__name")
    list_display = ("body", "title", "state", "type", "rating", "created", "modified")
    raw_id_fields = [
        "author",
        "channel",
        "network",
        "city",
        "upload",
        "member",
        "category",
    ]
    list_filter = (
        "type",
        "network__network_type",
        "state",
        Modified,
        Created,
        "rating",
        "welcome_post",
    )
    # form = PostForm

    fieldsets = (
        ("Basic", {"fields": ["author", "state", "category", "title", "body", "type"]}),
        (
            "Details",
            {
                "fields": [
                    "rating",
                    "channel",
                    "network",
                    "related_id",
                    "shareable",
                    "commentable",
                    "tags",
                    "mentioned_users",
                    "member",
                ]
            },
        ),
        ("Privacy", {"fields": ["content_privacy", "role_details", "custom_privacy"]}),
        (
            "Event",
            {
                "fields": [
                    "cost",
                    "link",
                    "starts",
                    "ends",
                    "phone",
                    "email",
                    "venue_name",
                ]
            },
        ),
        ("Offer", {"fields": ["price_high", "public", "condition", "fixed_price"]}),
        (
            "Question",
            {
                "fields": [
                    "show_results",
                    "city",
                    "collection_post",
                    "welcome_post",
                    "share_url",
                ]
            },
        ),
        (
            "Meeting",
            {
                "fields": [
                    "start_url",
                    "join_url",
                    "duration",
                    "meeting_id",
                    "recurrence",
                    "meeting_password",
                    "meeting_status",
                ]
            },
        ),
    )

    # def content(self, obj):
    #     if obj.content_type_id and obj.content_type_id != 17:
    #         if isinstance(obj.content, Network):
    #             return obj.content.name + '[Network]'


class PostAttachmentAdmin(admin.ModelAdmin):
    search_fields = ("post__title", "post__body", "post__author__username")
    raw_id_fields = ["post", "upload"]


class CategoryAdmin(admin.ModelAdmin):
    list_filter = ("type",)
    prepopulated_fields = {"slug": ("name",)}
    list_display = (
        "name",
        "slug",
        "type",
    )


# class ProductAdmin(admin.ModelAdmin):
#     prepopulated_fields = {'slug': ('name',)}
#     list_display = ('name', 'slug',)

admin.site.register(Post, PostAdmin)
admin.site.register(PostAttachment, PostAttachmentAdmin)
admin.site.register(Category, CategoryAdmin)
# admin.site.register(Product, ProductAdmin)
