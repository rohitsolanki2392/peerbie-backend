from django.contrib.admin import SimpleListFilter
from datetime import datetime, timedelta
from django.db.models import Q
from django.contrib.contenttypes.models import ContentType

from posts.models import Post
from uploads.models import GalleryItem
from .models import Voucher
from decimal import Decimal


class Trend(SimpleListFilter):
    title = "Trend"
    parameter_name = "created"

    def lookups(self, request, model_admin):
        lst = [
            ("0", "Today"),
            ("1", "Past 7 days"),
            ("2", "Last 1 Month"),
            ("3", "Last Year"),
        ]
        return lst

    def queryset(self, request, queryset):
        now = datetime.utcnow()

        if not self.value():
            return queryset

        if self.value() == "0":
            return queryset.filter(created__gte=now.date())

        if self.value() == "1":
            return queryset.filter(created__range=[now - timedelta(days=7), now])

        if self.value() == "2":
            return queryset.filter(created__gte=now - timedelta(days=30))

        if self.value() == "3":
            return queryset.filter(created__gte=now - timedelta(days=365))


class ContentFilterforLike(SimpleListFilter):

    title = "Content Type"
    parameter_name = "content_type"

    def lookups(self, request, model_admin):
        lst = [("0", "Post"), ("1", "GalleryItem")]
        return lst

    def queryset(self, request, queryset):

        post_ct_id = ContentType.objects.get_for_model(Post).id
        galleryitem_ct_id = ContentType.objects.get_for_model(GalleryItem).id
        if not self.value():
            return queryset
        if self.value() == "0":
            uids = queryset.filter(content_type_id=post_ct_id).values_list(
                "content_uid", flat=True
            )
            post_uids = Post.objects.filter(uid__in=uids).values_list("uid", flat=True)
            queryset = queryset.filter(
                content_type__pk=post_ct_id, content_uid__in=[post_uids]
            )
            return queryset

        if self.value() == "1":
            uids = queryset.filter(content_type_id=galleryitem_ct_id).values_list(
                "content_uid", flat=True
            )
            galleryitem_uids = GalleryItem.objects.filter(uid__in=uids).values_list(
                "uid", flat=True
            )
            queryset = queryset.filter(
                content_type__pk=galleryitem_ct_id, content_uid__in=galleryitem_uids
            )
            return queryset


class ContentFilterforComment(SimpleListFilter):

    title = "Content Type"
    parameter_name = "content_type"

    def lookups(self, request, model_admin):
        lst = [("0", "Post")]
        return lst

    def queryset(self, request, queryset):

        post_ct_id = ContentType.objects.get_for_model(Post).id
        if not self.value():
            return queryset
        if self.value() == "0":
            uids = queryset.filter(content_type_id=post_ct_id).values_list(
                "content_uid", flat=True
            )
            post_uids = Post.objects.filter(uid__in=uids).values_list("uid", flat=True)
            queryset = queryset.filter(
                content_type__pk=post_ct_id, content_uid__in=post_uids
            )
            return queryset


class ContentFilterforFlag(SimpleListFilter):

    title = "Content Type"
    parameter_name = "content_type"

    def lookups(self, request, model_admin):
        lst = [("0", "Post"), ("3", "GalleryItem"), ("4", "Deleted")]
        return lst

    def queryset(self, request, queryset):

        post_ct_id = ContentType.objects.get_for_model(Post).id
        galleryitem_ct_id = ContentType.objects.get_for_model(GalleryItem).id

        if not self.value():
            return queryset
        if self.value() == "0":
            uids = queryset.filter(content_type_id=post_ct_id).values_list(
                "content_uid", flat=True
            )
            post_uids = Post.objects.filter(uid__in=uids).values_list("uid", flat=True)
            queryset = queryset.filter(
                content_type__pk=post_ct_id, content_uid__in=post_uids
            )
            return queryset

        if self.value() == "3":
            uids = queryset.filter(content_type_id=galleryitem_ct_id).values_list(
                "content_uid", flat=True
            )
            galleryitem_uids = GalleryItem.objects.filter(uid__in=uids).values_list(
                "uid", flat=True
            )
            queryset = queryset.filter(
                content_type__pk=galleryitem_ct_id, content_uid__in=galleryitem_uids
            )
            return queryset

        if self.value() == "4":
            guids = queryset.filter(content_type_id=galleryitem_ct_id).values_list(
                "content_uid", flat=True
            )
            galleryitem_uids = GalleryItem.objects.filter(uid__in=guids).values_list(
                "uid", flat=True
            )
            guids = guids.exclude(content_uid__in=galleryitem_uids)
            queryset = queryset.filter(Q(content_uid__in=guids))
            return queryset


class StateFilter(SimpleListFilter):

    title = "State"
    parameter_name = "state"

    def lookups(self, request, model_admin):
        lst = [
            ("0", "Draft"),
            ("1", "Active"),
            ("2", "Archived"),
            ("3", "Deleted By System"),
            ("4", "Deleted By User"),
            ("5", "Deleted By Cascade"),
            ("6", "Deleted By Staff"),
            ("7", "Pending Activation"),
            ("8", "Merged"),
        ]
        return lst

    def queryset(self, request, queryset):

        post_ct_id = ContentType.objects.get_for_model(Post).id

        if not self.value():
            return queryset
        if self.value() == "0":
            uids = queryset.filter(content_type_id=post_ct_id).values_list(
                "content_uid", flat=True
            )
            post_uids = (
                Post.objects.filter(uid__in=uids)
                .filter(state=Post.States.DRAFT.value)
                .values_list("uid", flat=True)
            )
            queryset = queryset.filter(
                Q(content_type__pk=post_ct_id, content_uid__in=post_uids)
            )
            return queryset
        if self.value() == "1":
            ouids = queryset.filter(content_type_id=post_ct_id).values_list(
                "content_uid", flat=True
            )
            post_uids = (
                Post.objects.filter(uid__in=ouids)
                .filter(state=Post.States.ACTIVE.value)
                .values_list("uid", flat=True)
            )
            queryset = queryset.filter(
                Q(content_type__pk=post_ct_id, content_uid__in=post_uids)
            )
            return queryset
        if self.value() == "2":
            ouids = queryset.filter(content_type_id=post_ct_id).values_list(
                "content_uid", flat=True
            )
            post_uids = (
                Post.objects.filter(uid__in=ouids)
                .filter(state=Post.States.ARCHIVED.value)
                .values_list("uid", flat=True)
            )
            queryset = queryset.filter(
                Q(content_type__pk=post_ct_id, content_uid__in=post_uids)
            )
            return queryset
        if self.value() == "3":
            ouids = queryset.filter(content_type_id=post_ct_id).values_list(
                "content_uid", flat=True
            )
            post_uids = (
                Post.objects.filter(uid__in=ouids)
                .filter(state=Post.States.DELETED_BY_SYSTEM.value)
                .values_list("uid", flat=True)
            )
            queryset = queryset.filter(
                Q(content_type__pk=post_ct_id, content_uid__in=post_uids)
            )
            return queryset
        if self.value() == "4":
            ouids = queryset.filter(content_type_id=post_ct_id).values_list(
                "content_uid", flat=True
            )
            post_uids = (
                Post.objects.filter(uid__in=ouids)
                .filter(state=Post.States.DELETED_BY_USER.value)
                .values_list("uid", flat=True)
            )
            queryset = queryset.filter(
                Q(content_type__pk=post_ct_id, content_uid__in=post_uids)
            )
            return queryset
        if self.value() == "5":
            ouids = queryset.filter(content_type_id=post_ct_id).values_list(
                "content_uid", flat=True
            )
            post_uids = (
                Post.objects.filter(uid__in=ouids)
                .filter(state=Post.States.DELETED_ON_CASCADE.value)
                .values_list("uid", flat=True)
            )
            queryset = queryset.filter(
                Q(content_type__pk=post_ct_id, content_uid__in=post_uids)
            )
            return queryset
        if self.value() == "6":
            ouids = queryset.filter(content_type_id=post_ct_id).values_list(
                "content_uid", flat=True
            )
            post_uids = (
                Post.objects.filter(uid__in=ouids)
                .filter(state=Post.States.DELETED_BY_STAFF.value)
                .values_list("uid", flat=True)
            )
            queryset = queryset.filter(
                Q(content_type__pk=post_ct_id, content_uid__in=post_uids)
            )
            return queryset
        if self.value() == "7":
            uids = queryset.filter(content_type_id=post_ct_id).values_list(
                "content_uid", flat=True
            )
            post_uids = (
                Post.objects.filter(uid__in=uids)
                .filter(state=Post.States.PENDING_ACTIVATION.value)
                .values_list("uid", flat=True)
            )
            queryset = queryset.filter(
                content_type__pk=post_ct_id, content_uid__in=post_uids
            )
            return queryset


class DistanceFilterforClick(SimpleListFilter):

    title = "Distance"
    parameter_name = "distance"

    def lookups(self, request, model_admin):
        lst = [("0", "Nearby"), ("1", "On-Site"), ("2", "Unknown")]
        return lst

    def queryset(self, request, queryset):
        if not self.value():
            return queryset
        if self.value() == "0":
            queryset = queryset.filter(distance__lte=Decimal(1000))
            return queryset
        if self.value() == "1":
            queryset = queryset.filter(distance__lte=Decimal(150))
            return queryset
        if self.value() == "2":
            queryset = queryset.filter(distance__isnull=True)
            return queryset


class UserFilterforClick(SimpleListFilter):

    title = "User"
    parameter_name = "user"

    def lookups(self, request, model_admin):
        lst = [("0", "Signed"), ("1", "Unsigned")]
        return lst

    def queryset(self, request, queryset):
        if not self.value():
            return queryset
        if self.value() == "0":
            queryset = queryset.filter(user__isnull=False)
            return queryset
        if self.value() == "1":
            queryset = queryset.filter(user__isnull=True)
            return queryset


class VoucherStateFilter(SimpleListFilter):
    title = "state"
    parameter_name = "state"

    def lookups(self, request, model_admin):
        lst = [
            ("0", "Ok"),
            ("1", "Failed"),
            ("2", "Refunded"),
            ("3", "Expired"),
            ("4", "Unclaimed"),
            ("5", "Used"),
        ]
        return lst

    def queryset(self, request, queryset):

        if not self.value():
            return queryset

        if self.value() == "0":
            return queryset.filter(state=Voucher.States.OK.value)
        if self.value() == "1":
            return queryset.filter(state__exact=Voucher.States.FAILED.value)
        if self.value() == "2":
            return queryset.filter(state=Voucher.States.REFUNDED.value)
        if self.value() == "3":
            return queryset.filter(state=Voucher.States.EXPIRED.value)
        if self.value() == "4":
            return queryset.filter(state=Voucher.States.UNCLAIMED.value)
        if self.value() == "5":
            return queryset.exclude(used__isnull=True)
