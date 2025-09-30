from rest_framework import serializers
from geo.geo_utils import find_distance_between_points

from network_settings.models import Checkin

from networks.models import Member
from uploads.serializers import UploadSerializer
from geo.serializers import AddressSerializer
from users.serializers import UserSerializer
from api.serializers import BaseModelSerializer
from utils.cache.utils import cached


class RoleSerializer(BaseModelSerializer):
    def get_info(self, obj):
        return obj.summarized_for_user(self.user, member=self.member)

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop("network", None)
        self.user = kwargs.pop("user", None)
        self.member = kwargs.pop("member", None)
        super(RoleSerializer, self).__init__(*args, **kwargs)

    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "info": self.get_info(obj),
        }
        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return self._summarized(obj)


class DepartmentSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {"uid": obj.uid, "name": obj.name, "abbreviation": obj.abbreviation}
        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return self._summarized(obj)


class SubscriptionTemplateSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "name": obj.name,
            "fee": obj.fee,
            "cp_enabled": obj.cp_enabled,
            "filter_enabled": obj.filter_enabled,
            "renewal_freequency": obj.renewal_freequency,
            "trial_period": obj.trial_period,
            "hierarchy": obj.hierarchy,
            "fee_type": obj.fee_type,
            "support": obj.support,
            "support_fee": obj.support_fee,
            "network_type": obj.network_type,
            "network_sub_type": obj.network_sub_type,
            "subscription_type": obj.subscription_type,
            "external_purchase_link": obj.external_purchase_link,
            "stripe_price_id": obj.stripe_price_id,
            "points_ladder": obj.points_ladder,
            "reports": obj.reports,
            "customer_management": obj.customer_management,
            "admin_panel": obj.admin_panel,
            "role": obj.role_id,
            "network": obj.network_id,
        }
        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return self._summarized(obj)


class CheckinSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    @cached
    def _simplified(self, obj):
        return {
            "uid": obj.uid,
            "location": self.get_location(obj),
            "user": self.get_user(obj),
            "rating": obj.rating,
            "body": obj.body,
            "checkInDate": obj.checkin_date,
            "checkOutDate": obj.checkout_date,
            "network": obj.network_id,
        }

    def get_user(self, obj):
        return UserSerializer(obj.user, network=obj.network).data

    def get_location(self, obj):
        return obj.location.serialized_data if obj.location_id else None


# class CheckinSerializer(serializers.ModelSerializer, BaseSerializer):
#     user = serializers.SerializerMethodField()
#     location = serializers.SerializerMethodField()
#
#     class Meta:
#         model = Checkin
#         fields = "__all__"
#
#     def get_user(self, obj):
#         return UserSerializer(obj.user, network=obj.network).data
#
#     def get_location(self, obj):
#         return obj.location.serialized_data if obj.location_id else None


class LocationSerializer(BaseModelSerializer):

    def __init__(self, *args, **kwargs):
        self.include_is_owner = kwargs.pop("include_is_owner", False)
        super().__init__(*args, **kwargs)

    # @cached(timeout=10)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "created": obj.created,
            "venue_id": obj.venue_id,
            "source": obj.source,
            "category": self.get_category(obj),
            "name": obj.name,
            "address": self.get_address(obj),
            "image": self.get_image(obj),
            "location_pinned_image": self.get_has_pinned_image(obj),
            "rating": obj.rating,
            "website": obj.website,
            "phone": obj.phone,
            "point": self.get_point(obj),
            "reviews": self.get_reviews(obj),
            "distance": self.get_distance(obj),
            "average_rating": obj.average_rating,
            "user_ratings_count": obj.user_ratings_count,
            "checkin_count": self.get_checkin_count(obj),
            "image_urls": obj.image_urls,
            "isPromoted": obj.is_promoted,
            "ownership_status": obj.ownership_status,
        }
        if self.include_is_owner:
            data["is_owner"] = self.get_is_owner(obj)

        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return self._summarized(obj)

    def get_image(self, obj):
        """
        Returns array of images with priority:
        1. Pinned images from owner (first)
        2. Latest customer uploaded images (ordered by created_at desc)
        3. Fallback to obj.image if nothing else exists
        """
        images = []
        pinned_photos = obj.photos.filter(pinned=True).order_by("-created_at")
        images.extend([UploadSerializer(photo.upload).data for photo in pinned_photos])

        customer_photos = obj.photos.filter(is_owner_uploaded=False).order_by("-created_at")[:5]
        images.extend([UploadSerializer(photo.upload).data for photo in customer_photos])

        if not images and obj.image_id:
            images.append(UploadSerializer(obj.image).data)

        return images

    def get_address(self, obj):
        return AddressSerializer(obj.address).data

    def get_point(self, obj):
        return {
            "latitude": obj.point.y if obj.point else None,
            "longitude": obj.point.x if obj.point else None,
        }

    # def get_last_review(self, obj):
    #     return obj.last_review(self.user)

    def get_category(self, obj):
        return obj.category.name if obj.category_id else None

    def get_checkin_count(self, obj):
        network_id = self.network.uid if self.network else None
        return Checkin.summary_count_for_user(
            location=obj, network=network_id, user=self.user
        )

    def get_reviews(self, obj):
        if self.user:
            network_uids = Member.objects.filter(user=self.user).values_list(
                "network_id", flat=True
            )

            return CheckinSerializer(
                Checkin.objects.filter(
                    location=obj, network_id__in=network_uids
                ).order_by("-created"),
                many=True,
                user=self.user,
                network=self.network,
            ).data
        return []

    def get_distance(self, obj):
        if self.point and obj.point:
            return find_distance_between_points(
                obj.point.y, obj.point.x, self.point.y, self.point.x
            )
        elif self.network:
            return self.network.get_distance_of_network(obj.point)
        
    def get_is_owner(self, obj):
        member = self.member
        if not member:
            return False
        return obj.owner_member == member and obj.owner
    
    def get_has_pinned_image(self, obj):
        """
        Returns True if this location has any pinned photo, else False.
        """
        return obj.photos.filter(pinned=True).exists()


class SavedLocationSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "created": obj.created,
            "network": obj.network_id,
            "user": obj.user_id,
            "location": obj.location_id,
        }
        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return self._summarized(obj)


class LocationCategorySerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "created": obj.created,
            "network": obj.network_id,
            "category_id": obj.category_id,
            "name": obj.name,
        }
        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return self._summarized(obj)

class LocationPhotoSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        return {
            "photo_id": obj.id,
            "location_id": obj.location.uid,
            "upload": obj.upload.serialized_data if obj.upload else None,
            "pinned": obj.pinned,
            "is_owner_uploaded": obj.is_owner_uploaded,
            "is_mine": self.get_is_mine(obj),
            "uploaded_by": self.get_uploaded_by(obj),
        }

    def _simplified(self, obj):
        return self._summarized(obj)
    
    def get_is_mine(self, obj):
        member = self.member
        if not member:
            return False
        return obj.member == member
    
    def get_uploaded_by(self, obj):
        member = getattr(obj, "member", None)
        user = getattr(member, "user", None) if member else None
        name = None
        profile_photo = None
        if user:
            try:
                user_data = UserSerializer(user).data
                name = user_data.get("name")
                images = user_data.get("images", [])
                if images:
                    profile_photo = images[0] 
            except Exception:
                pass
        else:
            if member:
                name = getattr(member, "name", None)
                if getattr(member, "profile_photo", None):
                    try:
                        profile_photo = member.profile_photo.url
                    except Exception:
                        profile_photo = None
        return {
        "name": name,
        "upload_time": getattr(obj, "created_at", None),
        "profile_photo": profile_photo,
        }

class PromotionSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        return {
            "uid": obj.uid,
            "name": obj.name,
            "description": obj.description,
            "fine_print": obj.fine_print,
            "allow_comments": obj.allow_comments,
            # "image": obj.image.serialized_data if obj.image else None,
            "images": [img.serialized_data for img in obj.images.all()],

            "created": obj.created,
            "updated": obj.updated,
            "member": str(obj.member.uid) if obj.member else None,
            "location": str(obj.location.uid) if obj.location else None,
        }

    def _simplified(self, obj):
        return self._summarized(obj)