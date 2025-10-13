import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

from django.db.models import Q
from django.utils.translation import ugettext as _
from django.shortcuts import get_object_or_404
from django.contrib.auth.models import User
from django.contrib.gis.geos import Point
from django.contrib.gis.db.models.functions import GeometryDistance

from rest_framework.response import Response
from rest_framework import status

from api.views import BaseView
from api.exceptions import ErrorPermissions, ErrorBadRequest
from notifications.models import InAppNotificationType
from posts.models import PostAttachment
from network_settings.models import Location, Checkin, SavedLocation,LocationPhoto,Promotion,ClaimRequest
from ..forms import LocationForm, CheckinForm, SavedLocationForm
from ..models import Network, Member
from users.models import Profile
from uploads.models import Upload

from networks.models import Channel

from network_settings.serializers import (
    LocationSerializer,
    CheckinSerializer,
    SavedLocationSerializer,
    LocationCategorySerializer,
    LocationPhotoSerializer,
    PromotionSerializer,
)

from generic.views.generic import GenericForContentListView
from generic.models import Comment,Flag
from generic.serializers import CommentSerializer
from django.contrib.contenttypes.models import ContentType
from users.serializers import UserSerializer



class LocationListView(BaseView):
    """
    Lists all the locations in the system.

    url: alpha/locations/

    form: networks.forms.LocationForm

    """

    fields = []
    for f in LocationForm().fields:
        fields.append(
            {
                "name": f,
                "required": LocationForm().fields[f].required,
                "description": LocationForm().fields[f].help_text,
                "schema": coreschema.String(),
            }
        )

    schema = ManualSchema(
        fields=[
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
            for field in fields
        ]
    )

    serializer_class = LocationSerializer

    def paginate(self, queryset):
        """Paginator for all views."""
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.serializer_class(
                page, many=True, network=self.network, user=self.user, point=self.point
            )
            return self.get_paginated_response(serializer.data)
        else:
            serializer = self.serializer_class(
                queryset,
                many=True,
                network=self.network,
                user=self.user,
                point=self.point,
            )

        return Response(serializer.data)

    def get(self, request):
        queryset = Location.objects.all()
        category_slug = request.GET.get("category")
        if category_slug:
            queryset = queryset.filter(category__name__icontains=category_slug)
        self.point = None
        near = self.request.GET.get("near", None)
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        if near:
            try:
                self.point = self.parse_point(near)
            except:
                raise ErrorBadRequest(_("Invalid near parameter"))
        if self.point:
            queryset = queryset.order_by(-GeometryDistance("point", self.point))
        return self.paginate(queryset)

    def post(self, request):

        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network = self.data.get("network", None)
        if network:
            try:
                network = Network.objects.filter(uid=network).first()
            except:
                raise ErrorBadRequest("Invalid Network")
        form = LocationForm(self.data)
        if form.is_valid():
            location = form.save()
            location.save()
            form.save_m2m(location, user=self.user)
            location.delete_from_cache()
            if network:
                network.locations.add(location)
            serializer = LocationSerializer(
                instance=location, network=self.network, user=self.user
            )
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        else:
            raise ErrorBadRequest(form.errors)


class LocationDetailView(BaseView):

    """
    Provides the detail of location.

    url: alpha/locations/<location_uid>/

    form: networks.forms.LocationForm

    """

    serializer_class = LocationSerializer

    def parse_point(self, string):
        """Parse a latitude,longitude pair"""
        try:
            latitude, longitude = string.split(",")
            latitude, longitude = (float(latitude), float(longitude))
            return Point(longitude, latitude, srid=4326)
        except:
            raise ErrorBadRequest("Invalid near parameter")

    def get(self, request, location_uid,member_uid):
        self.point = None
        near = self.request.GET.get("near", None)
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        member = Member.objects.filter(uid=member_uid).first()
        if not member:
            return Response({"error": "Member not found"}, status=400)
        # location = get_object_or_404(Location, pk=location_uid)
        queryset = Location.objects.filter(pk=location_uid)

        if near:
            try:
                self.point = self.parse_point(near)
            except:
                raise ErrorBadRequest(_("Invalid near parameter"))
        if self.point:
            queryset = queryset.order_by(-GeometryDistance("point", self.point))
        location = queryset.first()

        serializer = LocationSerializer(
            instance=location, network=self.network, user=self.user, point=self.point, member=member, include_is_owner=True
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ChekinForLocationView(BaseView):
    """
    Lists all the checkins of the user within the given location.
    Note: Pass network = network_uid when creating check in for a specific network.

    url: alpha/locations/<location_uid>/checkins/

    form: networks.forms.CheckinForm

    """

    fields = []
    for f in CheckinForm().fields:
        fields.append(
            {
                "name": f,
                "required": CheckinForm().fields[f].required,
                "description": CheckinForm().fields[f].help_text,
                "schema": coreschema.String(),
            }
        )

    schema = ManualSchema(
        fields=[
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
            for field in fields
        ]
    )

    serializer_class = CheckinSerializer

    def get(self, request, location_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        location = get_object_or_404(Location, pk=location_uid)
        queryset = Checkin.objects.filter(location=location, user=self.user)
        return self.paginate(queryset)

    def post(self, request, location_uid):

        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network_uid = self.data.get("network", None)
        if network_uid:
            network = get_object_or_404(Network, uid=network_uid)
        else:
            network = None

        form = CheckinForm(self.data)
        if form.is_valid():
            checkin = form.save()
            checkin.user = self.user
            checkin.network = network
            checkin.save()

            if (
                network
                and (not network.static_locations)
                and checkin.location not in network.locations.all()
            ):
                network.locations.add(checkin.location)
                network.save()

            inappnotification_type = InAppNotificationType.objects.get(slug="check-in")
            checkin.create_inappnotifications(inappnotification_type, user=self.user)
            network.delete_from_cache()
            serializer = CheckinSerializer(
                instance=checkin, network=self.network, user=self.user
            )
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        else:
            raise ErrorBadRequest(form.errors)


class UserCheckinsView(BaseView):
    """
    Lists all the checkins of the user.

    url: alpha/users/<username>/checkins/

    """

    serializer_class = CheckinSerializer

    def get(self, request, username):
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        if self.user.profile.uid != username:
            raise ErrorPermissions()

        queryset = Checkin.objects.filter(user=self.user)
        return self.paginate(queryset)


class LocationForNetworkView(BaseView):
    """
    Lists all the locations of the network.

    url: alpha/networks/<network_uid>/locations/

    filter -- Filter locations options are filter=recommendations|checkin|saved

    """

    serializer_class = LocationSerializer

    def parse_point(self, string):
        """Parse a latitude,longitude pair"""
        try:
            latitude, longitude = string.split(",")
            latitude, longitude = (float(latitude), float(longitude))
            return Point(longitude, latitude, srid=4326)
        except:
            raise ErrorBadRequest("Invalid near parameter")

    def paginate(self, queryset):
        """Paginator for all views."""
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.serializer_class(
                page, many=True, network=self.network, user=self.user, point=self.point
            )
            return self.get_paginated_response(serializer.data)
        else:
            serializer = self.serializer_class(
                queryset,
                many=True,
                network=self.network,
                user=self.user,
                point=self.point,
            )

        return Response(serializer.data)

    def get(self, request, network_uid):
        self.point = None
        near = self.request.GET.get("near", None)

        network = get_object_or_404(Network, pk=network_uid)
        self._network = network

        if not self.user.is_authenticated:
            raise ErrorPermissions()

        if not Member.objects.filter(user=self.user, network=network).exists():
            raise ErrorPermissions()

        if near:
            try:
                self.point = self.parse_point(near)
            except:
                raise ErrorBadRequest(_("Invalid near parameter"))
        params = request.GET

        queryset = network.locations.all()
        filter_case = params.get("filter", None)
        if filter_case:
            if filter_case == "recommendations":
                post_uids = (
                    self.user.posts.all()
                    .filter(category__slug="recommendations")
                    .values_list("uid", flat=True)
                )
                uids = PostAttachment.objects.filter(
                    post_id__in=post_uids,
                    type=PostAttachment.AttachmentTypes.LOCATION.value,
                ).values_list("location_id", flat=True)
                queryset = queryset.filter(uid__in=uids)
            if filter_case == "checkin":
                uids = self.user.checkin_set.all().values_list("location_id", flat=True)
                queryset = queryset.filter(uid__in=uids)
            if filter_case == "saved":
                uids = SavedLocation.objects.filter(user=self.user).values_list(
                    "location_id", flat=True
                )
                queryset = queryset.filter(uid__in=uids)
        category_slug = params.get("category")
        query = params.get("query", None)
        if query:
            queryset = queryset.filter(
                Q(name__icontains=query)
                | Q(address__city__name__icontains=query)
                | Q(address__street1__icontains=query)
                | Q(category__name__icontains=query)
            )
        if category_slug:
            queryset = queryset.filter(category__name__icontains=category_slug)
        if self.point:
            queryset = queryset.annotate(
                distance=GeometryDistance("point", self.point)
            ).order_by("distance")

        return self.paginate(queryset)


class SavedLocationListView(BaseView):
    """
    Save Post

    contentType -- content type (network/contact)
    contentUid -- content uid in the case of networks

    url: alpha/locations/location_uid/save/

    form: networks.forms.SavedLocationForm

    """

    fields = []
    for f in SavedLocationForm().fields:
        fields.append(
            {
                "name": f,
                "required": SavedLocationForm().fields[f].required,
                "description": SavedLocationForm().fields[f].help_text,
                "schema": coreschema.String(),
            }
        )

    schema = ManualSchema(
        fields=[
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
            for field in fields
        ]
    )

    serializer_class = SavedLocationSerializer

    def post(self, request, location_uid):
        if self.user.is_authenticated:
            data = self.data.copy()
            form = SavedLocationForm(data)
            location = get_object_or_404(Location, pk=location_uid)
            if form.is_valid():
                if SavedLocation.objects.filter(
                    location_id=location_uid, user=self.user
                ).exists():
                    raise ErrorBadRequest(_("This location is already saved by user"))
                saved_location = form.save()
                saved_location.user = self.user
                saved_location.location = location
                saved_location.save()
                # inappnotification_type = InAppNotificationType.objects.get(slug='post-saved')
                # saved_location.create_inappnotifications(self.user, inappnotification_type)
                location.delete_from_cache()
                serializer = SavedLocationSerializer(
                    instance=location, network=self.network, user=self.user
                )
                return Response(serializer.data, status=status.HTTP_201_CREATED)
            else:
                raise ErrorBadRequest(form.errors)
        else:
            raise ErrorPermissions()


class SavedLocationForUserListView(SavedLocationListView):
    """
    Lists all user saved posts.

    network -- network_uid
    category -- Filter posts matching the category provided
    query -- Filter posts matching given query.

    url: alpha/users/<username>/savedposts/

    form: networks.forms.SavedLocationForm

    """

    serializer_class = SavedLocationSerializer

    def get(self, request, username):
        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        queryset = SavedLocation.objects.filter(user=user)

        params = self.request.GET
        if params.get("contacts"):
            queryset = queryset.filter(network__isnull=True)

        query = params.get("query", "")
        if query:
            queryset = queryset.filter(location__name__icontains=query)

        category_slug = params.get("category")
        if category_slug:
            queryset = queryset.filter(
                location__category__name__icontains=category_slug
            )

        network = params.get("network", None)
        if network:
            queryset = queryset.filter(network_id=network)

        return self.paginate(queryset.order_by("-created"))


class SavedLocationDetailView(BaseView):
    """
    Unsave saved location.


    url: alpha/users/<username>/savedlocations/<savedlocation_id>

    """

    serializer_class = SavedLocationSerializer

    def delete(self, request, username, pk):
        """
        Implementation of saved post object deletion.
        """
        SavedLocation.objects.filter(uid=pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class LocationCategoryForNetworkView(BaseView):
    """
    Lists all the locations of the network.

    url: alpha/networks/<network_uid>/locationcategories/

    """

    serializer_class = LocationCategorySerializer

    def get(self, request, network_uid):

        network = get_object_or_404(Network, pk=network_uid)
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        if not Member.objects.filter(user=self.user, network=network).exists():
            raise ErrorPermissions()

        queryset = network.location_categories.all()
        category_slug = self.request.GET.get("category")
        if category_slug:
            queryset = queryset.filter(name__icontains=category_slug)

        return self.paginate(queryset)
    
class ClaimBusinessView(BaseView):
    """Any member of the network can claim this business"""
    def post(self, request, location_uid,member_uid):
        try:
            location = Location.objects.get(uid=location_uid)
        except Location.DoesNotExist:
            return Response({"error": "Location not found"}, status=status.HTTP_404_NOT_FOUND)

        member = Member.objects.filter(uid = member_uid).first()
        if not member:
            return Response({"error": "Member not found"}, status=status.HTTP_400_BAD_REQUEST)
        
        if ClaimRequest.objects.filter(location=location,member=member,status=ClaimRequest.Status.APPROVED).exists():
            return Response(
                {"error": "You already own this business."},status=status.HTTP_400_BAD_REQUEST)
        
        if location.ownership_status == Location.OwnershipStatus.CLAIMED.value:
            return Response({"error": "Location already claimed"}, status=status.HTTP_400_BAD_REQUEST)

        if ClaimRequest.objects.filter(location=location, member=member, status=ClaimRequest.Status.PENDING).exists():
            return Response({"message": "You already submitted a claim request."}, status=status.HTTP_200_OK)

        claim = ClaimRequest.objects.create(location=location, member=member)

        notification_type = InAppNotificationType.objects.get(slug="business-claim-request")

        admins = Member.objects.filter(
            network=member.network,
            type=Member.Types.Admin.value
        ).select_related("user")  
        for admin_member in admins:
            print("Admin Member:", admin_member)
            location.create_inappnotifications(
                user=member.user,
                inappnotification_type=notification_type,
            )
        return Response({
            "message": "Claim request submitted successfully.",
            "claim_id": str(claim.uid),
            "location": {"uid": str(location.uid), "name": location.name},
            "member": {"uid": str(member.uid), "name": member.user.get_full_name()},
            "status": claim.status,
            "created_at": claim.created_at
        })

class ListClaimRequestsView(BaseView):
    def get(self, request, location_uid):
        network_uid = request.query_params.get("network_uid")
        if not network_uid:
            return Response({"error": "network_uid is required"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            network = Network.objects.get(uid=network_uid)
        except Network.DoesNotExist:
            return Response({"error": "Network not found"}, status=status.HTTP_404_NOT_FOUND)
        is_admin = (Member.objects.filter(network=network,type=Member.Types.Admin.value,user=request.user).exists() 
                    or network.admin == request.user)
        if not is_admin:
            return Response({"error": "You do not have permission to view claim requests."},status=status.HTTP_403_FORBIDDEN)

        try:
            location = Location.objects.get(uid=location_uid)
        except Location.DoesNotExist:
            return Response({"error": "Location not found"}, status=status.HTTP_404_NOT_FOUND)

        claims = ClaimRequest.objects.filter(
            location=location,
            status=ClaimRequest.Status.PENDING
        ).select_related("location", "member__user").order_by("-created_at")

        data = []
        for claim in claims:
            member = claim.member
            user = member.user if member else None
            profile_image = None
            if user:
                try:
                    user_data = UserSerializer(user).data
                    images = user_data.get("images", [])
                    if images:
                        profile_image = images[0]
                except Exception:
                    profile_image = None

            data.append({
                    "claimId": str(claim.uid),
                    "location": {
                        "uid": str(claim.location.uid),
                        "name": claim.location.name,
                    },
                    "member": {
                        "uid": str(member.uid),
                        "name": member.user.get_full_name(),
                        "profileImage": profile_image,
                    },
                    "status": claim.status,
                    "requestedAt": claim.created_at,
                })
        return Response(data, status=status.HTTP_200_OK)

class ApproveClaimView(BaseView):
    def post(self, request, claim_uid):
        network_uid = request.data.get("network_uid")   
        if not network_uid:
            return Response({"error": "network_uid is required"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            claim = ClaimRequest.objects.get(uid=claim_uid)
        except ClaimRequest.DoesNotExist:
            return Response({"error": "Claim request not found for this ID"}, status=status.HTTP_404_NOT_FOUND)

        location = claim.location
        member = claim.member

        try:
            network = Network.objects.get(uid=network_uid)
        except Network.DoesNotExist:
            return Response({"error": "Network not found"}, status=status.HTTP_404_NOT_FOUND)

        if not (
            Member.objects.filter(network=network, type=Member.Types.Admin.value, user=request.user).exists()
            or network.admin == request.user
        ):
            return Response({"error": "You do not have permission to approve this claim."}, status=status.HTTP_403_FORBIDDEN)

        if claim.status == ClaimRequest.Status.APPROVED:
            return Response({"message": "This claim request is already approved."}, status=status.HTTP_200_OK)

        if claim.status == ClaimRequest.Status.REJECTED:
            return Response({"error": "This claim request has already been rejected."}, status=status.HTTP_400_BAD_REQUEST)

        if location.ownership_status == Location.OwnershipStatus.CLAIMED.value:
            return Response({"error": "Business already claimed by another member."}, status=status.HTTP_400_BAD_REQUEST)

        claim.status = ClaimRequest.Status.APPROVED
        claim.save()

        location.ownership_status = Location.OwnershipStatus.CLAIMED.value
        location.owner_member = member
        location.owner = True
        location.save()

        notification_type = InAppNotificationType.objects.get(slug="business-claim-approved")
        location.create_inappnotifications(
            user=member.user,
            inappnotification_type=notification_type,
        )

        return Response({"message": "Claim approved successfully"}, status=status.HTTP_200_OK)
   
class RejectClaimView(BaseView):
    def post(self, request, claim_uid):
        network_uid = request.data.get("network_uid")   
        if not network_uid:
            return Response({"error": "network_uid is required"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            claim = ClaimRequest.objects.get(uid=claim_uid)
        except ClaimRequest.DoesNotExist:
            return Response({"error": "Claim request not found for this ID"}, status=status.HTTP_404_NOT_FOUND)

        try:
            network = Network.objects.get(uid=network_uid)
        except Network.DoesNotExist:
            return Response({"error": "Network not found"}, status=status.HTTP_404_NOT_FOUND)

        if not (
            Member.objects.filter(network=network, type=Member.Types.Admin.value, user=request.user).exists()
            or network.admin == request.user
        ):
            return Response({"error": "You do not have permission to reject this claim."}, status=status.HTTP_403_FORBIDDEN)

        if claim.status == ClaimRequest.Status.APPROVED:
            return Response({"error": "This claim request is already approved and cannot be rejected."}, status=status.HTTP_400_BAD_REQUEST)

        if claim.status == ClaimRequest.Status.REJECTED:
            return Response({"message": "This claim request is already rejected."}, status=status.HTTP_200_OK)

        if claim.status == ClaimRequest.Status.PENDING:
            claim.status = ClaimRequest.Status.REJECTED
            claim.save()

            notification_type = InAppNotificationType.objects.get(slug="business-claim-rejected")
            claim.location.create_inappnotifications(
                user=claim.member.user,
                inappnotification_type=notification_type,
            )
            claim.delete()
            return Response({"message": "Claim request rejected successfully"}, status=status.HTTP_200_OK)

        return Response({"error": "Invalid claim status for rejection."}, status=status.HTTP_400_BAD_REQUEST)

class UnclaimBusinessView(BaseView):
    def post(self, request, location_uid, member_uid):
        location = get_object_or_404(Location, uid=location_uid)
        member = get_object_or_404(Member, uid=member_uid)

        if location.ownership_status != Location.OwnershipStatus.CLAIMED.value:
            return Response({"error": "This business is not claimed"}, status=400)

        is_owner = location.owner_member == member
        is_admin = Member.objects.filter(network=member.network, type=Member.Types.Admin.value, uid=member_uid).exists()

        if not (is_owner or is_admin):
            return Response({"error": "Only owner and admin can unclaim this business"}, status=403)
        
        old_owner = location.owner_member
        ClaimRequest.objects.filter(location=location,status=ClaimRequest.Status.APPROVED).delete()

        location.ownership_status = Location.OwnershipStatus.UNCLAIMED.value
        location.owner = False
        location.owner_member = None
        location.save()

        notification_type = InAppNotificationType.objects.get(slug="business-unclaimed")

        if is_admin and old_owner:
            location.create_inappnotifications(
                user=old_owner.user,
                inappnotification_type=notification_type,
            )

        admins = Member.objects.filter(network=member.network, type=Member.Types.Admin.value)
        for admin in admins:
            location.create_inappnotifications(
                user=admin.user,
                inappnotification_type=notification_type,
            )

        return Response({"message": "Business unclaimed successfully"}, status=status.HTTP_200_OK)


class MenuView(BaseView):
    """Get, Add/Update, Delete menu link of a location. Only owner can add/update/delete menu link"""
    def get(self, request, location_uid, member_uid):
        """Any member can view the menu link"""
        try:
            location = Location.objects.get(uid=location_uid)
            member = Member.objects.filter(uid=member_uid).first()
            if not member:
                return Response({"error": "Member not found"}, status=status.HTTP_400_BAD_REQUEST)

            return Response({"menu_link": location.menu_link})
        except Location.DoesNotExist:
            return Response({"error": "Location not found"}, status=404)

    def post(self, request, location_uid, member_uid):
        """Only owner can add/update menu link"""
        try:
            location = Location.objects.get(uid=location_uid)

            if location.ownership_status != Location.OwnershipStatus.CLAIMED.value:
                return Response({"error": "You are not allowed to update menu"}, status=403)

            member = Member.objects.filter(uid=member_uid).first()
            if not member:
                return Response({"error": "Member not found"}, status=status.HTTP_400_BAD_REQUEST)

            if location.owner_member != member or not location.owner:
                return Response({"error": "Only owner can update menu"}, status=403)

            menu_link = request.data.get("menu_link")
            if not menu_link:
                return Response({"error": "Menu link is required"}, status=400)

            location.menu_link = menu_link
            location.save(update_fields=["menu_link"])
            return Response({"message": "Menu added successfully"})

        except Location.DoesNotExist:
            return Response({"error": "Location not found"}, status=404)

    def delete(self, request, location_uid, member_uid):
        """Only owner can delete menu link"""
        try:
            location = Location.objects.get(uid=location_uid)

            if location.ownership_status != Location.OwnershipStatus.CLAIMED.value:
                return Response({"error": "You are not allowed to delete menu"}, status=403)

            member = Member.objects.filter(uid=member_uid).first()
            if not member:
                return Response({"error": "Member not found"}, status=status.HTTP_400_BAD_REQUEST)

            if location.owner_member != member or not location.owner:
                return Response({"error": "Only owner can delete menu"}, status=403)

            location.menu_link = None
            location.save(update_fields=["menu_link"])
            return Response({"message": "Menu deleted successfully"})

        except Location.DoesNotExist:
            return Response({"error": "Location not found"}, status=404)
        
class OwnerPhotoListCreateView(BaseView):
    """Owner: list photos / upload photo"""
    serializer_class = LocationPhotoSerializer

    def get(self, request, location_uid, member_uid):
        """List all photos of a location"""
        location = get_object_or_404(Location, uid=location_uid)
        member = Member.objects.filter(uid = member_uid).first()
        if not member:
                return Response({"error": "Member not found"}, status=status.HTTP_400_BAD_REQUEST)
        if location.owner_member != member or not location.owner:
                return Response({"error": "Only owner can see photos"}, status=403)

        photos = LocationPhoto.objects.filter(location=location).order_by("-created_at")
        return self.paginate(photos)   

    def post(self, request, location_uid, member_uid):
        """Owner uploads multiple photos"""
        location = get_object_or_404(Location, uid=location_uid)
        member = Member.objects.filter(uid=member_uid).first()
        if not member:
            return Response({"error": "Member not found"}, status=status.HTTP_400_BAD_REQUEST)
        if location.owner_member != member or not location.owner:
            return Response({"error": "Only owner can add the photo"}, status=403)

        upload_id = request.data.get("upload_id")
        if not upload_id:
            return Response({"error": "upload_ids is required"}, status=400)

        upload_ids = upload_id.split("|")
        photos = []
        for uid in upload_ids:
            try:
                upload = Upload.objects.get(uid=uid.strip())
                photo = LocationPhoto.objects.create(
                    location=location,
                    upload=upload,
                    is_owner_uploaded=True,
                    member=member
                )
                photos.append(photo)
            except Upload.DoesNotExist:
                continue 

        serializer = LocationPhotoSerializer(photos, many=True)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

class OwnerPinPhotoView(BaseView):
    """Owner: pin a photo"""

    def post(self, request, location_uid,member_uid, photo_id):
        location = get_object_or_404(Location, uid=location_uid)
        member = Member.objects.filter(uid = member_uid).first()
        if not member:
                return Response({"error": "Member not found"}, status=status.HTTP_400_BAD_REQUEST)
        if location.owner_member != member or not location.owner:
                return Response({"error": "Only owner can pin the photo"}, status=403)
        photo = get_object_or_404(LocationPhoto, pk=photo_id, location=location)

        LocationPhoto.objects.filter(location=location, pinned=True).update(pinned=False)
        photo.pinned = True
        photo.save(update_fields=["pinned"])

        return Response({"message": "Photo pinned successfully"}, status=status.HTTP_200_OK)


class OwnerDeletePhotoView(BaseView):
    """Owner: delete a photo"""

    def delete(self, request, location_uid, member_uid):
        location = get_object_or_404(Location, uid=location_uid)
        member = Member.objects.filter(uid=member_uid).first()
        if not member:
            return Response({"error": "Member not found"}, status=status.HTTP_400_BAD_REQUEST)
        if location.owner_member != member or not location.owner:
            return Response({"error": "Only owner can delete photo"}, status=403)

        photo_id = request.data.get("photo_id")
        if not photo_id:
            return Response({"error": "photo_ids is required"}, status=400)

        photo_ids = photo_id.split("|")
        deleted_count = 0
        already_deleted = []
        for pid in photo_ids:
            try:
                photo = LocationPhoto.objects.get(pk=pid, location=location)
                photo.delete()
                deleted_count += 1
            except LocationPhoto.DoesNotExist:
                already_deleted.append(pid)

        return Response(
            {
                "message": f"{deleted_count} photos deleted successfully",
                "note": f"Photos with IDs {', '.join(already_deleted)} were already deleted or do not exist"
                if already_deleted else None
            },
            status=status.HTTP_200_OK
        )
class CustomerPhotoView(BaseView):
    """Customer: upload, list, and delete their photos"""

    serializer_class = LocationPhotoSerializer

    def get(self, request, location_uid, member_uid):
        """List all photos with is_mine flag"""
        location = get_object_or_404(Location, uid=location_uid)
        member = Member.objects.filter(uid=member_uid).first()
        if not member:
            return Response({"error": "Member not found"}, status=status.HTTP_400_BAD_REQUEST)

        photos = LocationPhoto.objects.filter(location=location).order_by("-created_at")
        serializer = self.serializer_class(photos, many=True, member=member)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request, location_uid, member_uid):
        """Upload one or more photos"""
        location = get_object_or_404(Location, uid=location_uid)
        member = Member.objects.filter(uid=member_uid).first()
        if not member:
            return Response({"error": "Member not found"}, status=status.HTTP_400_BAD_REQUEST)

        upload_id = request.data.get("upload_id")
        if not upload_id:
            return Response({"error": "upload_id is required"}, status=400)

        upload_ids = upload_id.split("|")
        photos = []
        for uid in upload_ids:
            try:
                upload = Upload.objects.get(uid=uid.strip()).first()
                if not upload:
                    continue
                photo = LocationPhoto.objects.create(
                    location=location,
                    upload=upload,
                    is_owner_uploaded=False,
                    member=member
                )
                photos.append(photo)
            except Upload.DoesNotExist:
                continue

        serializer = LocationPhotoSerializer(photos, many=True)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def delete(self, request, location_uid, member_uid):
        """Delete only photos uploaded by the member"""
        location = get_object_or_404(Location, uid=location_uid)
        member = Member.objects.filter(uid=member_uid).first()
        if not member:
            return Response({"error": "Member not found"}, status=status.HTTP_400_BAD_REQUEST)

        photo_id = request.data.get("photo_id")
        if not photo_id:
            return Response({"error": "photo_id is required"}, status=400)

        photo_ids = photo_id.split("|")
        deleted_count = 0
        not_found = []
        print("Photo IDs to delete:", photo_ids)

        for pid in photo_ids:
            try:
                photo = LocationPhoto.objects.get(pk=pid, location=location)
                if photo.member != member:
                    print("Photo belongs to you, cannot be deleted",photo.member == member)
                    return Response(
                        {"error": f"Photo with ID {pid} belongs to you, cannot be deleted"},
                        status=status.HTTP_403_FORBIDDEN,
                    )

                photo.delete()
                deleted_count += 1
            except LocationPhoto.DoesNotExist:
                not_found.append(pid)

        return Response(
            {
                "message": f"{deleted_count} photos deleted successfully",
                "not_found": (
                    f"Photos with IDs {', '.join(not_found)} do not exist or are already deleted"
                    if not_found else None
                ),
            },
            status=status.HTTP_200_OK,
        )


class PromotionListCreateView(BaseView):
    """List all promotions of a location."""

    def get(self, request, location_uid, member_uid):
        location = get_object_or_404(Location, uid=location_uid)
        promotions = Promotion.objects.filter(location=location)
        member = get_object_or_404(Member, uid=member_uid)
        if not member:
                return Response({"error": "Member not found"}, status=status.HTTP_400_BAD_REQUEST)
        serializer = PromotionSerializer(promotions, many=True)
        return Response(serializer.data, status=200)
    
    def post(self, request, location_uid, member_uid):
        location = get_object_or_404(Location, uid=location_uid)
        member = get_object_or_404(Member, uid=member_uid)

        if location.owner_member != member or not location.owner:
            return Response({"error": "Only owner can create promotion"}, status=403)

        data = request.data.copy()

        channel_uid = data.get("channel")
        channel = None
        if channel_uid:
            channel = Channel.objects.filter(uid=channel_uid).first()

        promotion = Promotion.objects.create(
            location=location,
            member=member,
            name=data.get("name"),
            description=data.get("description"),
            fine_print=data.get("fine_print"),
            allow_comments=data.get("allow_comments", True),
            content_privacy=data.get("content_privacy"),
            custom_privacy=data.get("custom_privacy"),
            channel=channel,
        )

        images_str = data.get("images")
        if images_str:
            image_uids = [uid.strip() for uid in images_str.split("|") if uid.strip()]
            uploads = Upload.objects.filter(uid__in=image_uids)
            if uploads.exists():
                promotion.images.add(*uploads)

        if not location.is_promoted:
            location.is_promoted = True
            location.save(update_fields=["is_promoted"])

        serializer = PromotionSerializer(promotion)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

class PromotionDetailView(BaseView):
    """Get promotion details."""

    def get(self, request, location_uid,member_uid, promotion_uid):
        location = get_object_or_404(Location, uid=location_uid)

        try:
            promotion = Promotion.objects.get(uid=promotion_uid, location=location)
        except Promotion.DoesNotExist:
            return Response(
                {"error": "Promotion not found"},
                status=status.HTTP_404_NOT_FOUND
            )
        serializer = PromotionSerializer(promotion)
        return Response(serializer.data, status=status.HTTP_200_OK)
    
    def put(self, request, location_uid,member_uid, promotion_uid):
        """Full update of promotion"""
        location = get_object_or_404(Location, uid=location_uid)
        member = get_object_or_404(Member, uid=member_uid)

        if location.owner_member != member or not location.owner:
            return Response({"error": "Only owner can create promotion"}, status=403)
        try:
            promotion = Promotion.objects.get(uid=promotion_uid, location=location)
        except Promotion.DoesNotExist:
            return Response(
                {"error": "Promotion not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        data = request.data.copy()
        channel_uid = data.get("channel")
        channel = None
        if channel_uid:
            channel = Channel.objects.filter(uid=channel_uid).first()

        promotion.name = data.get("name", promotion.name)
        promotion.description = data.get("description", promotion.description)
        promotion.fine_print = data.get("fine_print", promotion.fine_print)
        promotion.allow_comments = data.get("allow_comments", promotion.allow_comments)
        promotion.content_privacy = data.get("content_privacy", promotion.content_privacy)
        promotion.custom_privacy = data.get("custom_privacy", promotion.custom_privacy)
        promotion.channel = channel or promotion.channel
        promotion.save()

        images_str = data.get("images")
        if images_str is not None:
            promotion.images.clear()
            image_uids = [uid.strip() for uid in images_str.split("|") if uid.strip()]
            uploads = Upload.objects.filter(uid__in=image_uids)
            if uploads.exists():
                promotion.images.add(*uploads)

        serializer = PromotionSerializer(promotion)
        return Response(serializer.data, status=status.HTTP_200_OK)
    
    def delete(self, request, location_uid, member_uid, promotion_uid):
        """Only Owner Delete a promotion"""

        location = get_object_or_404(Location, uid=location_uid)
        member = get_object_or_404(Member, uid=member_uid) 

        try:
            promotion = Promotion.objects.get(uid=promotion_uid, location=location)
        except Promotion.DoesNotExist:
            return Response(
                {"error": "Promotion not found or already deleted"},
                status=status.HTTP_404_NOT_FOUND
            )

        if location.owner_member != member or not location.owner:
            return Response({"error": "Only owner can create promotion"}, status=403)
        
        promotion.delete()
        remaining_count = Promotion.objects.filter(location=location).count()
        if remaining_count == 0:
            location.is_promoted = False
        else:
            location.is_promoted = True  
        location.save(update_fields=["is_promoted"])
        return Response(
            {"message": "Promotion deleted successfully"},
            status=status.HTTP_200_OK
        )
class CommentForPromotionListView(GenericForContentListView):
    __generic_class__ = Comment
    __content_class__ = Promotion
    serializer_class = CommentSerializer

    def get(self, request, promotion_uid):
        content_type = ContentType.objects.get_for_model(Promotion)

        promotion = get_object_or_404(Promotion.objects.only("uid"), uid=promotion_uid)
        print("promotion", promotion.uid)
        queryset = Comment.objects.filter(
            content_type=content_type,
            content_uid=promotion.uid,
            parent__isnull=True
        )
        queryset = queryset.annotate_for_user(self.user).order_by("-modified")

        return self.process_queryset(request, queryset)


class ReportPhotoView(BaseView):
    """Members can report a photo"""

    def post(self, request, location_uid, member_uid, photo_id):
        location = get_object_or_404(Location, uid=location_uid)
        member = Member.objects.filter(uid=member_uid).first()
        if not member:
            return Response({"error": "Member not found"}, status=400)

        photo = get_object_or_404(LocationPhoto, pk=photo_id, location=location)
        photo_url = photo.upload.url 

        reason = request.data.get("reason")
        text = request.data.get("text", "")

        valid_reasons = Flag.get_reasons().get("LocationPhoto", {})
        if reason not in valid_reasons.keys():
            return Response({"error": "Invalid reason"}, status=400)
        
        photo_ct = ContentType.objects.get_for_model(LocationPhoto)

        flag, created = Flag.objects.get_or_create(
            user=member.user,
            content_type=photo_ct,
            content_uid=photo.id,
            defaults={
                "reason": reason,
                "text": text,
                "network": member.network,
            },
        )

        if not created:
            return Response(
                {"error": "You have already reported this photo."},
                status=400
            )

        inapp_type = InAppNotificationType.objects.get(slug="photo-flagged")

        admins = Member.objects.filter(
            network=member.network,
            type=Member.Types.Admin.value
        ).select_related("user")

        for admin in admins:
            msg = flag.create_inappnotifications(
                user=admin.user,
                inappnotification_type=inapp_type,
            )
            msg.follow_url = photo_url
            msg.save()

        if location.owner_member:
            msg = flag.create_inappnotifications(
                user=admin.user,
                inappnotification_type=inapp_type,
            )
            msg.follow_url = photo_url
            msg.save()

        return Response(
            {"message": "Photo reported successfully"},
            status=status.HTTP_201_CREATED,
        )
