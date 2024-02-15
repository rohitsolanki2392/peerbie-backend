from django.contrib import admin
from utils.helpers import admin_url_for_object
from django.db.models import Q
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from django.utils.safestring import mark_safe

from django.http import HttpResponseRedirect
from urllib.parse import urlencode
from django.conf import settings
from uploads.models import GalleryItem
from networks.models import Network
from posts.models import Post
from .models import (
    Voucher,
    Purchase,
    Request,
    RSVP,
    Comment,
    Like,
    Dislike,
    Flag,
    Welcome,
    Invite,
    Reminder,
)
from generic.filters import (
    Trend,
    ContentFilterforLike,
    ContentFilterforComment,
    ContentFilterforFlag,
    StateFilter,
    DistanceFilterforClick,
    UserFilterforClick,
    VoucherStateFilter,
)
from networks.filters import Created, Modified


DEFAULT_VOUCHER_REFUND_DAYS = getattr(settings, "PAYMENTS_DEFAULT_VOUCHER_REFUND_DAYS")


class VoucherAdmin(admin.ModelAdmin):
    search_fields = ["uid", "user__username", "user__email"]
    list_display = [
        "name",
        "created",
        "code",
        "user",
        "payments_list",
        "state",
        "used",
        "refunded",
    ]
    raw_id_fields = ["user", "gift_user"]
    list_filter = [VoucherStateFilter, Created, "item_type"]  # , ExclusiveTypeFilter]
    ordering = ["-created"]
    list_per_page = 20

    def queryset(self, request):
        qs = super(VoucherAdmin, self).queryset(request)
        qs = qs.extra(
            select={
                "account": "select name from contributors_account,offers_offer\
         where generic_voucher.content_uid=offers_offer.uid and offers_offer.account_id=contributors_merchant.uid"
            },
        )
        return qs

    def name(self, obj):
        return obj.__unicode__()

    def refund(self, request, queryset):
        "Refunds the voucher to the user"

        # ~ voucher_ids = set([p.uid for p in queryset])
        selected = request.POST.getlist(admin.ACTION_CHECKBOX_NAME)
        selected = ",".join(selected)
        url = reverse("admin:refund") + "?"
        return HttpResponseRedirect(url + urlencode({"ids": selected}))

    def payments_list(self, obj):
        "Display links to the payments on this voucher"
        result = ""
        for payment in obj.payments.all():
            result += '%s <a href="%s">(Link)</a><br>' % (
                str(payment),
                admin_url_for_object(payment),
            )

        return mark_safe(result)

    payments_list.short_description = "payments"
    payments_list.allow_tags = True

    refund.short_description = "Refund selected vouchers"

    actions = [refund]

    # def get_search_results(self, request, queryset, search_term):
    #     queryset1, use_distinct = super(VoucherAdmin, self).get_search_results(request, queryset, search_term)
    #     if search_term:
    #         uids = queryset.values_list('content_uid', flat=True)
    #         offer_uids = Offer.objects.filter(uid__in=uids).\
    #             filter(Q(merchant__admin__username__icontains=search_term) |
    #                    Q(merchant__name__icontains=search_term) |
    #                    Q(product_name__icontains=search_term)).values_list('uid', flat=True)
    #         queryset = queryset.filter(content_uid__in=offer_uids)
    #     return queryset, use_distinct


class PurchaseAdmin(admin.ModelAdmin):
    search_fields = ["uid", "user__username", "user__email"]
    list_display = [
        "deal",
        "account_name",
        "user",
        "created",
        "redemption_amount",
        "total_spent",
    ]
    list_filter = [Trend]  # ,ExclusiveTypeFilter]

    raw_id_fields = ["user"]

    def queryset(self, request):
        qs = super(PurchaseAdmin, self).queryset(request)
        qs = qs.extra(
            select={
                "account": "SELECT contributors_account.name FROM contributors_account \
                    INNER JOIN offers_offer ON contributors_account.uid = \
                    offers_offer.account_id WHERE offers_offer.uid = \
                    generic_purchase.content_uid",
                "deal_name": "SELECT offers_offer.product_name FROM offers_offer\
                    WHERE offers_offer.uid = generic_purchase.content_uid ",
            },
        )
        return qs

    def account_name(self, obj):
        try:
            account_name = obj.content.account.name
        except:
            account_name = ""
        return account_name

    def deal(self, obj):
        return obj.content.product_name if obj.content else None

    # def get_search_results(self, request, queryset, search_term):
    #     queryset1, use_distinct = super(PurchaseAdmin, self).get_search_results(request, queryset, search_term)
    #     if search_term:
    #         uids = queryset.values_list('content_uid', flat=True)
    #         offer_uids = Offer.objects.filter(uid__in=uids).\
    #             filter(Q(account__admin__username__icontains=search_term) |
    #                    Q(account__name__icontains=search_term) |
    #                    Q(product_name__icontains=search_term)).values_list('uid', flat=True)
    #         queryset = queryset.filter(content_uid__in=offer_uids)
    #     return queryset, use_distinct

    account_name.admin_order_field = "account"
    deal.admin_order_field = "deal_name"


class RequestAdmin(admin.ModelAdmin):
    search_fields = ["users__username"]
    list_display = [
        "content",
        "total_requests",
        "total_user_requests",
        "country_name",
        "created",
        "modified",
    ]
    list_filter = ["request_type", "state", Created, Modified]
    raw_id_fields = ["users"]

    def queryset(self, request):
        qs = super(RequestAdmin, self).queryset(request)
        qs = qs.extra(
            select={
                "user_count": "SELECT COUNT(*) FROM generic_contentrequest_users WHERE generic_contentrequest_users.contentrequest_id = generic_contentrequest.uid",
                "total_reqs": "SELECT generic_contentrequest.anonymous_requests + \
                    (SELECT COUNT(*) FROM generic_contentrequest_users WHERE generic_contentrequest_users.contentrequest_id = generic_contentrequest.uid)",
            },
        )
        return qs

    def content(self, obj):
        return str(obj.content)

    def country_name(self, obj):
        return (
            obj.content.country.name
            if obj.content and getattr(obj.content, "country", None)
            else None
        )

    def total_requests(self, obj):
        return obj.total_requests

    def total_user_requests(self, obj):
        return obj.users.count()

    def get_search_results(self, request, queryset, search_term):
        queryset1, use_distinct = super(RequestAdmin, self).get_search_results(
            request, queryset, search_term
        )
        return queryset, use_distinct

    total_user_requests.admin_order_field = "user_count"
    total_requests.admin_order_field = "total_reqs"


class DislikeAdmin(admin.ModelAdmin):
    list_display = ["offer", "user", "created"]
    search_fields = ["user__username"]
    list_filter = [Created]  # GenericExclusiveTypeFilter
    raw_id_fields = ["user"]

    def queryset(self, request):
        qs = super(DislikeAdmin, self).queryset(request)
        qs = qs.extra(
            select={
                "offer": "SELECT product_name FROM offers_offer WHERE offers_offer.uid = generic_dislike.content_uid",
            },
        )
        return qs

    def offer(self, obj):
        return obj.content.product_name if obj.content else None

    # def get_search_results(self, request, queryset, search_term):
    #     queryset1, use_distinct = super(DislikeAdmin, self).\
    #         get_search_results(request, queryset, search_term)
    #     if search_term:
    #         uids = queryset.values_list('content_uid', flat=True)
    #         offer_uids = Offer.objects.filter(uid__in=uids).\
    #             filter(Q(product_name__icontains=search_term)).values_list('uid', flat=True)
    #         queryset = queryset.filter(Q(content_uid__in=offer_uids) | Q(user__username__icontains=search_term))
    #     return queryset, use_distinct

    offer.admin_order_field = "offer"


class LikeAdmin(admin.ModelAdmin):
    list_display = ["content", "user", "created"]
    search_fields = ["user__username"]
    list_filter = [Created, ContentFilterforLike]
    raw_id_fields = ["user"]

    def queryset(self, request):
        qs = super(LikeAdmin, self).queryset(request)
        # offer_ct_id = ContentType.objects.get_for_model(Offer).id
        # event_ct_id = ContentType.objects.get_for_model(Event).id
        galleryitem_ct_id = ContentType.objects.get_for_model(GalleryItem).id
        post_ct_id = ContentType.objects.get_for_model(Post).id
        comment_ct_id = ContentType.objects.get_for_model(Comment).id
        qs = qs.extra(
            select={
                "content_name": "select e.name from events_event e inner join \
                        uploads_gallery ON CAST(e.uid as UUID) = uploads_gallery.content_uid\
                        inner join uploads_galleryitem on uploads_gallery.uid= uploads_galleryitem.gallery_id\
                        WHERE uploads_galleryitem.uid = generic_like.content_uid and \
                        generic_like.content_type_id=%s) union all\
                    (select  generic_comment.text from generic_comment where \
                        generic_comment.uid = generic_like.content_uid and \
                        generic_like.content_type_id=%s) union all \
                    (select  posts_post.body from posts_post where \
                        posts_post.uid = generic_like.content_uid and \
                        generic_like.content_type_id=%s)"
                % (galleryitem_ct_id, comment_ct_id, post_ct_id)
            }
        )
        return qs

    def content(self, obj):
        if obj.content:
            if isinstance(obj.content, GalleryItem):
                if obj.content.gallery and obj.content.gallery.content:
                    return obj.content.gallery.content.name + "[GalleryItem]"
                else:
                    return "[GalleryItem]"
            elif isinstance(obj.content, Post):
                return obj.content.body + "[Post]"
            elif isinstance(obj.content, Comment):
                return obj.content.text + "[Comment]"
        else:
            return None

    def get_search_results(self, request, queryset, search_term):
        queryset1, use_distinct = super(LikeAdmin, self).get_search_results(
            request, queryset, search_term
        )
        if search_term:
            uids = queryset.filter(
                content_type=ContentType.objects.get_for_model(GalleryItem)
            ).values_list("content_uid", flat=True)
            uids = (
                GalleryItem.objects.filter(uid__in=uids)
                .filter(caption__icontains=search_term)
                .values_list("uid", flat=True)
            )
            post_uids = queryset.filter(
                content_type=ContentType.objects.get_for_model(Post)
            ).values_list("content_uid", flat=True)
            post_uids = (
                Post.objects.filter(uid__in=post_uids)
                .filter(
                    Q(title__icontains=search_term) | Q(body__icontains=search_term)
                )
                .values_list("uid", flat=True)
            )
            comment_uids = queryset.filter(
                content_type=ContentType.objects.get_for_model(Post)
            ).values_list("content_uid", flat=True)
            comment_uids = (
                Comment.objects.filter(uid__in=post_uids)
                .filter(text__icontains=search_term)
                .values_list("uid", flat=True)
            )
            uids = [uid for uid in uids]
            uids.extend([uid for uid in post_uids])
            uids.extend([uid for uid in comment_uids])
            queryset = queryset.filter(
                Q(content_uid__in=uids) | Q(user__username__icontains=search_term)
            )
        return queryset, use_distinct

    content.admin_order_field = "content_name"


class CommentAdmin(admin.ModelAdmin):
    list_display = ["content", "user", "created", "text"]
    search_fields = ["user__username"]
    list_filter = [
        Created,
        ContentFilterforComment,
        StateFilter,
    ]  # GenericExclusiveTypeFilter
    raw_id_fields = ["user", "parent"]

    def queryset(self, request):
        qs = super(CommentAdmin, self).queryset(request)
        post_ct_id = ContentType.objects.get_for_model(Post).id
        qs = qs.extra(
            select={
                "target": "SELECT posts_post.body as name FROM posts_post\
                            WHERE posts_post.uid = generic_comment.content_uid and \
                            generic_comment.content_type_id="
                + str(post_ct_id)
                + ") as result",
            },
        )
        return qs

    def content(self, obj):
        if obj.content:
            if isinstance(obj.content, Post) and (
                obj.content.body or obj.content.title
            ):
                return (obj.content.body or obj.content.title) + "[Post]"
        return None

    def get_search_results(self, request, queryset, search_term):
        queryset1, use_distinct = super(CommentAdmin, self).get_search_results(
            request, queryset, search_term
        )
        if search_term:
            post_uids = queryset.filter(
                content_type=ContentType.objects.get_for_model(Post)
            ).values_list("content_uid", flat=True)
            post_uids = (
                Post.objects.filter(uid__in=post_uids)
                .filter(
                    Q(title__icontains=search_term) | Q(body__icontains=search_term)
                )
                .values_list("uid", flat=True)
            )
            uids = []
            uids.extend([uid for uid in post_uids])
            queryset = queryset.filter(
                Q(content_uid__in=uids)
                | Q(user__username__icontains=search_term)
                | Q(text__icontains=search_term)
            )
        return queryset, use_distinct

    content.admin_order_field = "target"


class RSVPAdmin(admin.ModelAdmin):
    list_display = ["event", "user", "created"]
    search_fields = ["user__username"]
    list_filter = [Created, "attending"]  # GenericExclusiveTypeFilter
    raw_id_fields = ["user"]

    def queryset(self, request):
        qs = super(RSVPAdmin, self).queryset(request)
        qs = qs.extra(
            select={
                "event": "SELECT name FROM events_event WHERE events_event.uid = generic_rsvp.content_uid",
            },
        )
        return qs

    def event(self, obj):
        return obj.content.name if obj.content else None

    # def get_search_results(self, request, queryset, search_term):
    #     queryset1, use_distinct = super(RSVPAdmin, self).\
    #         get_search_results(request, queryset, search_term)
    #     uids = queryset.values_list('content_uid', flat=True)
    #     event_uids = Event.objects.filter(uid__in=uids).\
    #         filter(name__icontains=search_term).\
    #         values_list('uid', flat=True)
    #     queryset = queryset.filter(Q(content_uid__in=event_uids) | Q(user__username__icontains=search_term))
    #     return queryset, use_distinct

    event.admin_order_field = "event"


class FlagAdmin(admin.ModelAdmin):
    list_display = ["content", "user", "created"]
    search_fields = ["user__username"]
    list_filter = [
        Created,
        ContentFilterforFlag,
        StateFilter,
    ]  # GenericExclusiveTypeFilter
    raw_id_fields = ["user"]

    def queryset(self, request):
        qs = super(FlagAdmin, self).queryset(request)

        galleryitem_ct_id = ContentType.objects.get_for_model(GalleryItem).id
        post_ct_id = ContentType.objects.get_for_model(Post).id
        qs = qs.extra(
            select={
                "target": "SELECT e.name as name FROM uploads_galleryitem INNER JOIN\
                            uploads_gallery ON uploads_gallery.uid = uploads_galleryitem.gallery_id INNER JOIN\
                            events_event e ON CAST(e.uid as UUID) = uploads_gallery.content_uid WHERE\
                            uploads_galleryitem.uid = generic_flag.content_uid and \
                            generic_flag.content_type_id="
                + str(galleryitem_ct_id)
                + "\
                            UNION ALL\
                            SELECT posts_post.body as name FROM posts_post\
                            WHERE posts_post.uid = generic_flag.content_uid and \
                            generic_flag.content_type_id="
                + str(post_ct_id)
                + ") as result",
            },
        )
        return qs

    def content(self, obj):
        if obj.content:
            if isinstance(obj.content, Network):
                return obj.content.name + "[Network]"
            elif isinstance(obj.content, GalleryItem):
                if obj.content.gallery and obj.content.gallery.content:
                    return obj.content.gallery.content.name + "[GalleryItem]"
                else:
                    return "[GalleryItem]"
            elif isinstance(obj.content, Post):
                return obj.content.body + "[Post]"
        else:
            return None

    content.admin_order_field = "target"

    def get_search_results(self, request, queryset, search_term):
        queryset1, use_distinct = super(FlagAdmin, self).get_search_results(
            request, queryset, search_term
        )
        if search_term:
            galleryitem_uids = queryset.filter(
                content_type=ContentType.objects.get_for_model(GalleryItem)
            ).values_list("content_uid", flat=True)
            galleryitem_uids = (
                GalleryItem.objects.filter(uid__in=galleryitem_uids)
                .filter(caption__icontains=search_term)
                .values_list("uid", flat=True)
            )
            post_uids = queryset.filter(
                content_type=ContentType.objects.get_for_model(Post)
            ).values_list("content_uid", flat=True)
            post_uids = (
                Post.objects.filter(uid__in=post_uids)
                .filter(
                    Q(title__icontains=search_term) | Q(body__icontains=search_term)
                )
                .values_list("uid", flat=True)
            )
            uids = []
            uids.extend([uid for uid in galleryitem_uids])
            uids.extend([uid for uid in post_uids])
            queryset = queryset.filter(
                Q(content_uid__in=uids) | Q(user__username__icontains=search_term)
            )
        return queryset, use_distinct


# class ClickAdmin(admin.ModelAdmin):
#     search_fields = ('user__username', 'user__first_name', 'user__email')
#     raw_id_fields = ('user', 'device')
#     list_filter = ('false_click', DistanceFilterforClick,
#                    UserFilterforClick, Created, 'platform')     # ClicksExclusiveFilter

#     list_display = ('user', 'created', 'distance')


class WelcomeAdmin(admin.ModelAdmin):
    search_fields = ("user__username", "user__first_name", "user__email")
    raw_id_fields = ("user", "welcomed_user")

    list_display = ("content_name", "user", "welcomed_user", "created")

    def content_name(self, obj):
        return obj.content.__str__()


class InviteAdmin(admin.ModelAdmin):
    search_fields = (
        "user__username",
        "user__first_name",
        "user__email",
        "invited_user__username",
        "invited_user__first_name",
        "invited_user__email",
    )
    raw_id_fields = ("user", "invited_user")

    list_display = (
        "user",
        "invited_user",
        "created",
        "context",
        "context_id",
        "state",
        "method",
        "method_value",
    )


class ReminderAdmin(admin.ModelAdmin):
    search_fields = ("user__username", "user__first_name", "user__email")
    raw_id_fields = ("user",)

    list_display = ("user", "created", "content", "reminder_at")


#
admin.site.register(Voucher, VoucherAdmin)
admin.site.register(Purchase, PurchaseAdmin)
admin.site.register(Request, RequestAdmin)
admin.site.register(RSVP, RSVPAdmin)
admin.site.register(Comment, CommentAdmin)
admin.site.register(Like, LikeAdmin)
admin.site.register(Dislike, DislikeAdmin)
admin.site.register(Flag, FlagAdmin)
# admin.site.register(Click, ClickAdmin)
admin.site.register(Welcome, WelcomeAdmin)
admin.site.register(Invite, InviteAdmin)
admin.site.register(Reminder, ReminderAdmin)
