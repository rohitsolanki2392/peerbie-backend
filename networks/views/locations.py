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
from network_settings.models import Location, Checkin, SavedLocation
from ..forms import LocationForm, CheckinForm, SavedLocationForm
from ..models import Network, Member
from users.models import Profile

from network_settings.serializers import (
    LocationSerializer,
    CheckinSerializer,
    SavedLocationSerializer,
    LocationCategorySerializer,
)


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

    def get(self, request, location_uid):

        self.point = None
        near = self.request.GET.get("near", None)
        if not self.user.is_authenticated:
            raise ErrorPermissions()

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
            instance=location, network=self.network, user=self.user, point=self.point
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