from django.contrib.auth.models import User
from django.utils.translation import ugettext as _
from django.shortcuts import get_object_or_404

from rest_framework.response import Response
from rest_framework import status

from api.views import BaseView
from api.exceptions import ErrorBadRequest, ErrorPermissions
from networks.models import Network, Member
from notifications.models import InAppNotificationType, InAppNotifications

from ..models import RelationshipStatus, Relationship
from ..serializers import RelationshipSerializer
from users.models import Profile


class RelationShipListView(BaseView):
    """
    Lists all the relationships between the users with the given relationship slug.
    Also allows the user to create new relationships with given user.

    filter -- Filter relationship with given network

    url: alpha/users/<username>/relationships/<status_slug>/
    """

    serializer_class = RelationshipSerializer

    def get_relationship_status_or_404(self, status_slug):
        try:
            return RelationshipStatus.objects.by_slug(status_slug)
        except RelationshipStatus.DoesNotExist:
            raise ErrorBadRequest(_("Invalid relationship slug"))

    def get(self, request, username, status_slug):
        """Get the user's details"""
        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        network = self.request.GET.get("network", None)
        if not network and self.network:
            network = str(self.network.uid)

        relationship_status = self.get_relationship_status_or_404(status_slug)
        if relationship_status.login_required and not self.user.is_authenticated:
            raise ErrorPermissions()
        if relationship_status.private and not self.user == user:
            raise ErrorPermissions()

        if status_slug == "followers":
            queryset = Relationship.objects.filter(
                to_user=user, status=relationship_status
            )
        else:
            queryset = Relationship.objects.filter(
                from_user=user, status=relationship_status
            )
        if network and network != "contact":
            network = get_object_or_404(Network.objects.only("uid"), pk=network)
            self.network = network
            queryset = queryset.filter(network=network)

        return self.paginate(queryset)

    def post(self, request, username, status_slug):

        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        relationship_status = self.get_relationship_status_or_404(status_slug)

        if not self.user == user:
            raise ErrorPermissions()

        add_user = self.data.get("user", None)
        follow = self.data.get("follow", False)
        state = self.data.get("state", 0)
        label = self.data.get("label", None)
        network = self.data.get("network", None)
        if not follow and "follow" in status_slug:
            follow = True
        if network:
            network = get_object_or_404(Network, pk=network)
        else:
            network = self.network
        if not network:
            raise ErrorBadRequest(_("Network uid is required"))
        if not Member.objects.filter(user=self.user, network=network).exists():
            raise ErrorPermissions("User is not a member of this network")

        if add_user is not None:
            profile = get_object_or_404(Profile, uid=add_user)
            add_user = profile.user
            if not Member.objects.filter(user=add_user, network=network).exists():
                raise ErrorBadRequest(_("User you are trying to follow is no longer a member of this network"))

            if not relationship_status:
                relationship_status = RelationshipStatus.objects.following()

            if not Relationship.objects.filter(
                from_user=self.user,
                to_user=add_user,
                status=relationship_status,
                network=network,
            ).exists():
                relationship = Relationship(
                    from_user=self.user, to_user=add_user, follow=follow, state=state, network=network
                )
                relationship.status = relationship_status
                if label is not None:
                    relationship.label = label
                relationship.save()
                inappnotification_type = InAppNotificationType.objects.get(
                    slug="new-follower"
                )
                relationship.create_inappnotifications(
                    user=self.user, inappnotification_type=inappnotification_type
                )

            else:
                raise ErrorBadRequest(_("Relationship already exists"))
        else:
            raise ErrorBadRequest(_("User is required"))

        serializer = RelationshipSerializer(
            instance=relationship,
            network=network,
            user=self.user,
            request=self.request,
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def delete(self, request, username, status_slug):
        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        relationship_status = self.get_relationship_status_or_404(status_slug)

        if not self.user == user:
            raise ErrorPermissions()

        remove_user = request.GET.get("user", None)
        network = request.GET.get("network", None)
        if network and not Network.objects.filter(uid=network).exists():
            raise ErrorBadRequest(_("Invalid network"))
        network = Network.objects.get(uid=network) if network else None
        if remove_user is not None:
            profile = get_object_or_404(Profile, uid=remove_user)
            remove_user = profile.user

            if not relationship_status:
                relationship_status = RelationshipStatus.objects.following()
            if network:
                Relationship.objects.filter(
                    from_user=self.user,
                    to_user=remove_user,
                    status=relationship_status,
                    network=network,
                ).delete()
            else:
                Relationship.objects.filter(
                    from_user=self.user, to_user=remove_user, status=relationship_status
                ).delete()
        else:
            raise ErrorBadRequest(_("User is required"))
        return Response(status=status.HTTP_204_NO_CONTENT)

    def paginate(self, queryset):
        """Paginator for all views."""

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.serializer_class(
                page,
                many=True,
                network=self.network,
                user=self.user,
                request=self.request,
            )
            return self.get_paginated_response(serializer.data)
        else:
            serializer = self.serializer_class(
                queryset,
                many=True,
                network=self.network,
                user=self.user,
                request=self.request,
            )
        return Response(serializer.data)


class RelationshipUpdateView(BaseView):
    """
    Allows the user to change the state of relationship, i.e., to accept or reject a requesting relationship

    url: alpha/users/relationships/<relationship_id>/
    """

    serializer_class = RelationshipSerializer

    def put(self, request, username, relationship_id):

        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        relationship = get_object_or_404(Relationship, pk=relationship_id)

        if not self.user == user:
            raise ErrorPermissions()

        if relationship.from_user != user and relationship.to_user != user:
            raise ErrorPermissions()

        state = self.data.get("state", 0)
        relationship.state = int(state)
        relationship.save()
        relationship.refresh_from_db()
        if relationship.state == Relationship.States.Accepted.value:
            reverse_relationship, created = Relationship.objects.get_or_create(
                from_user=relationship.to_user, to_user=relationship.from_user, network=relationship.network,
                status=relationship.status)
            reverse_relationship.state = Relationship.States.Accepted.value
            reverse_relationship.follow = True
            reverse_relationship.save()

        for ina in InAppNotifications.objects.filter(network=relationship.network, content_uid=relationship.uid):
            ina.delete_from_cache()
        serializer = RelationshipSerializer(
            instance=relationship,
            network=self.network,
            user=self.user,
            request=self.request,
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)