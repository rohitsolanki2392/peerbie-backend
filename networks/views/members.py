import ast
import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

from random import randint
from datetime import datetime, timedelta, date
from validate_email import validate_email
import dateutil.parser as dparser
from functools import reduce

from django.utils import translation
from django.db.models.functions import Coalesce
from django.views.decorators.csrf import csrf_exempt
from django.utils.translation import ugettext as _
from django.shortcuts import get_object_or_404, render
from django.db.models import Q, Count, OuterRef, Subquery, IntegerField, Exists

from django.contrib.contenttypes.models import ContentType
from django.contrib.auth.models import User
from django.conf import settings
from django.views.generic import View as GenericView
from django.utils.decorators import method_decorator

from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny

from api.views import BaseView
from api.exceptions import ErrorPermissions, ErrorBadRequest

from geo.models import City
from notifications.models import InAppNotifications, InAppNotificationType
from posts.models import Post, PostAttachment
from network_settings.models import NetworkRole, Role, MemberRole, SubscriptionTemplate
from generic.models import Invite, Flag, Comment
from relationships.models import RelationshipStatus, Relationship
from folders.models import Folder
from issues.models import Customer, Issue, ToDo, Project
from users.serializers import ActivityLogSerializer, AgentProfileSerializer
from users.models import ActivityLog, Profile

from ..models import (
    filterable_roles,
    Member,
    Channel,
    ChannelMember,
    Network,
    UserActivityLog,
)
from ..forms import NetworkMemberForm
from ..tasks import (
    membership_verification_email,
    membership_verification_sms,
    update_membership,
)
from payments.models import Reward, RewardTrigger, Transaction, NetworkCurrentPlan
from networks.serializers import (
    MemberSerializer,
    MemberListSerializer,
    MemberBaseSerializer,
)
from utils.helpers import (
    update_role_details,
    get_privacy_settings_filtered_results,
    update_visible_users_with_member_creation,
)
from payments.serializers import RewardBaseSerializer


class MembershipListView(BaseView):
    """
    Lists all the members of the network with given network uid.

    lastLogin -- Filter members who had loged in within the days provided.
    query -- Filter members matching the query provided
    filter -- Filter members with given state (active|pending|inactive)
    verified -- Filter members with validated profile
    sorting -- Sorts the queryset according to the value provided.

    url: alpha/networks/<network_uid>/members/

    form: users.forms.ExternalUserSignupForm

    """

    fields = [
        {
            "name": "member_id",
            "required": False,
            "description": "Member uids seperated by '|'",
            "schema": coreschema.String(),
        },
        {
            "name": "action",
            "required": False,
            "description": "Action",
            "schema": coreschema.String(),
        },
    ]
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

    serializer_class = MemberSerializer

    def filter_results(self, queryset, member=None):
        params = self.request.GET
        similar_to_member_filters = []
        if member and member.role_details:
            similar_to_member_filters = list(member.role_details.keys())
        filter_name = params.get("filter", "")
        last_login = (
            params["lastLogin"]
            if params.get("lastLogin", False)
            else params.get("lastlogin", None)
        )
        if filter_name == "active":
            queryset = queryset.filter(state=Member.States.Active.value)
        elif filter_name == "pending":
            queryset = queryset.filter(state=Member.States.Pending.value)
        elif filter_name == "inactive":
            queryset = queryset.filter(state=Member.States.Denied.value)
        elif filter_name:
            raise ErrorBadRequest(_("Invalid filter %s") % filter_name)

        if params.get("status", None):
            queryset = queryset.filter(availability_status=params.get("status"))
        if last_login:
            try:
                last_login = int(last_login)
                timeago = datetime.utcnow() - timedelta(days=int(last_login))
                queryset = queryset.filter(user__last_login__gte=timeago.date())
            except:
                raise ErrorBadRequest(_("Please provide an integer for lastLogin"))
        role = params.get("role", None)
        for item in similar_to_member_filters:
            if params.get(item, None):
                queryset = queryset.filter(
                    role_details__icontains='"%s": "%s"' % (item, params[item])
                )
        if role is not None:
            queryset = queryset.filter(member_role__role__slug=role)

        channel = params.get("channel", None)
        if channel:
            channel_uids = [i.strip() for i in channel.split(",")]
            if Channel.objects.filter(uid__in=channel_uids).exists():
                member_uids = ChannelMember.objects.filter(
                    channel_id__in=channel_uids
                ).values_list("member_id", flat=True)
                queryset = queryset.filter(uid__in=member_uids)
            else:
                raise ErrorBadRequest(_("Please provide a valid channel"))

        query = params.get("query", "")
        if query:
            query_parts = query.split()
            if len(query_parts) > 1:
                    first_name, last_name = query_parts[0], query_parts[1]
                    queryset = queryset.filter(
                        Q(user__first_name__icontains=first_name) & 
                        Q(user__last_name__icontains=last_name))
            else:
                first_name = query_parts[0]
                queryset = queryset.filter(
                    Q(user__first_name__icontains=first_name) | 
                    Q(user__last_name__icontains=first_name)
                )
            print("Filtered queryset:", queryset)
        city = params.get("city", None)
        if city:
            if not City.objects.filter(uid=city).exists():
                raise ErrorBadRequest(_("Please provide a valid city"))
            queryset = queryset.filter(Q(current_location__address__city_id=city) |
                                       Q(hometown_location__address__city_id=city))
        sorting_name = params.get("sorting", None)
        if sorting_name == "name":
            queryset = sorted(queryset, key=lambda a: a.name.lower())
        elif sorting_name == "name_desc":
            queryset = sorted(queryset, key=lambda a: a.name.lower(), reverse=True)
        elif sorting_name == "joined":
            queryset = queryset.order_by(*["-joined"])
        elif sorting_name == "joined_asc":
            queryset = queryset.order_by(*["joined"])
        elif sorting_name == "points":
            queryset = sorted(queryset, key=lambda m: m.points, reverse=True)
        elif sorting_name == "month_points":
            queryset = sorted(queryset, key=lambda m: m.month_points, reverse=True)
        elif sorting_name == "distance":
            if self.user.profile.city:
                point = self.user.profile.city.point
                queryset = queryset.distance(
                    point, field_name="user__profile__city__point"
                ).order_by("distance")
            else:
                raise ErrorBadRequest(_("User has no city to sort this filter"))
        elif not sorting_name:
            queryset = queryset.order_by(*["-joined"])
        if not sorting_name:
            queryset = queryset.order_by("user__first_name")

        if params.get("membership_level"):
            queryset = queryset.filter(
                membership_level__name=params.get("membership_level")
            )
        if params.get("membership_status"):
            queryset = queryset.filter(
                member_transaction__status=Transaction.MembershipStatus.from_slug(
                    params.get("membership_status")
                )
            )
        if params.get("renewal_status"):
            queryset = queryset.filter(
                membership_level__renewal_freequency=SubscriptionTemplate.RenewalFreequencies.from_slug(
                    params.get("renewal_status")
                )
            )
        if params.get("trial_period"):
            queryset = queryset.filter(
                member_transaction__on_trial=Transaction.TrialChoices.from_slug(
                    params.get("trial_period")
                )
            )

        for key in filterable_roles():
            if key in params:
                search_pattern = '"%s": "%s"' % (key, params[key])
                queryset = queryset.filter(role_details__icontains=search_pattern)
        custom_privacy = params.get("custom_privacy")
        if custom_privacy:
            custom_privacy = ast.literal_eval(custom_privacy)
            queryset = queryset.filter(user__id__in=custom_privacy)

        return queryset

    def load_and_check_ownership(self, network_uid):
        """
        Loads database objects and checks ownership.
        """
        network = self.network
        member = (
            Member.objects.filter(user=self.user, network=network)
            .values("type")
            .first()
        )
        if (not self.user.id == network.admin_id) and not (
            member and member["type"] == Member.Types.Admin.value
        ):
            raise ErrorPermissions()
        return network

    def post(self, request, network_uid):
        network = self.load_and_check_ownership(network_uid)
        post_data = self.data
        member_uids = post_data.get("member_id", "")
        action = post_data.get("action")
        member_uids = [uid.strip() for uid in member_uids.split("|")]
        if member_uids:
            if action == "admin":
                Member.objects.filter(network=network, uid__in=member_uids).update(
                    type=Member.Types.Admin.value
                )
                for member in Member.objects.filter(
                    network=network, uid__in=member_uids
                ).only("uid"):
                    member.delete_from_cache()
            elif action == "normal":
                Member.objects.filter(network=network, uid__in=member_uids).update(
                    type=Member.Types.Normal.value
                )
                for member in Member.objects.filter(
                    network=network, uid__in=member_uids
                ).only("uid"):
                    member.delete_from_cache()
            network.delete_from_cache()
            return Response(
                {"success": "Successfully updated members"},
                status=status.HTTP_201_CREATED,
            )
        raise ErrorBadRequest(
            {"error": 'Send memberId, multiple values separated by "|"'}
        )

    def get(self, request, network_uid):
        """Returns a list of Members associated with a Network"""
        network = self.network
        self._network = network
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        queryset = Member.objects.filter(network=network, visibility=True).exclude(
            user__profile__ai_agent_config__workflow_agent=True
        )
        member = self.member

        if (self.user.id == network.admin_id) or (
            member and member.type == Member.Types.Admin.value
        ):
            admin_member = True
            queryset = queryset.filter(
                state__in=[Member.States.Active.value, Member.States.Pending.value]
            )
        else:
            admin_member = False
            queryset = queryset.filter(state=Member.States.Active.value)

        if member and member.role and member.role.slug == "external":
            channel_uids = ChannelMember.objects.filter(member=member).values_list(
                "channel_id", flat=True
            )
            member_uids = ChannelMember.objects.filter(
                channel_id__in=channel_uids
            ).values_list("member_id", flat=True)
            queryset = queryset.filter(uid__in=member_uids)
        else:
            if not admin_member or request.GET.get("external_members"):
                queryset = queryset.exclude(member_role__role__slug="external")

        issues_exists = Exists(
            Issue.objects.filter(user=OuterRef("user"), network=network)
        )
        todos_exists = Exists(
            ToDo.objects.filter(user=OuterRef("user"), network=network)
        )
        customers_exists = Exists(
            Customer.objects.filter(user=OuterRef("user"), network=network)
        )

        active_members = (
            Member.objects.filter(
                network=OuterRef("network"), state=Member.States.Active.value
            )
            .values("network")
            .annotate(active_members_count=Count("uid"))
            .values("active_members_count")
        )

        pending_members = (
            Member.objects.filter(
                network=OuterRef("network"), state=Member.States.Pending.value
            )
            .values("network")
            .annotate(pending_members_count=Count("uid"))
            .values("pending_members_count")
        )

        manager_exists = Exists(Member.objects.filter(manager=OuterRef("pk")))

        queryset = queryset.select_related(
            "network", "user", "member_role", "member_role__role", "manager"
        ).annotate(
            **{
                "tasksExists": todos_exists,
                "issuesExists": issues_exists,
                "customerExists": customers_exists,
                "active_members_count": Subquery(
                    active_members, output_field=IntegerField()
                ),
                "pending_membership_count": Subquery(
                    pending_members, output_field=IntegerField()
                ),
                "manager_exists": manager_exists,
            }
        )

        queryset = self.filter_results(queryset, member)
        if self.user.is_authenticated:
            queryset = queryset.annotate_for_user(self.user)

        return self.paginate(queryset)


class UserMembershipDetailView(BaseView):
    """
    Get the details of the membership of the requesting user with membership_uid.
    Allows users to edit these values : weeklyEmail, dealPush, autoRenew, eventPush, announcementEmail,
    announcementPush, memberInfo, memberId, state
    Also allows the user to delete the membership, to leave from the network.

    url: alpha/users/<username>/memberships/<membership_uid>/

    form: networks.forms.ContributorForm
    """

    fields = [
        {
            "name": "state",
            "required": False,
            "description": "State",
            "schema": coreschema.String(),
        },
        {
            "name": "sms_code",
            "required": False,
            "description": "Sms Cede",
            "schema": coreschema.String(),
        },
        {
            "name": "privacy_settings",
            "required": False,
            "description": "Privacy Settings",
            "schema": coreschema.Object(),
        },
        {
            "name": "role",
            "required": False,
            "description": "Role",
            "schema": coreschema.String(),
        },
        {
            "name": "visibility",
            "required": False,
            "description": "Role",
            "schema": coreschema.String(),
        },
        {
            "name": "availability_status",
            "required": False,
            "description": "Availability Status",
            "schema": coreschema.String(),
        },
        {
            "name": "bio_line",
            "required": False,
            "description": "Bio Line",
            "schema": coreschema.String(),
        },
        {
            "name": "{{role_slug}}",
            "required": False,
            "description": "role slug",
            "schema": coreschema.Object(),
        },
    ]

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

    serializer_class = MemberSerializer

    def get(self, request, username, member_uid):

        if not self.network:
            raise ErrorBadRequest("app_id not found in the query param")

        network = self.network

        if not self.user.is_authenticated:
            raise ErrorPermissions()

        issues = Issue.objects.filter(user=OuterRef("user"), network=network)
        todos = ToDo.objects.filter(user=OuterRef("user"), network=network)
        customers = Customer.objects.filter(user=OuterRef("user"), network=network)
        active_members = (
            Member.objects.filter(
                network=OuterRef("network"), state=Member.States.Active.value
            )
            .values("network")
            .annotate(active_members_count=Count("uid"))
            .values("active_members_count")
        )

        pending_members = (
            Member.objects.filter(
                network=OuterRef("network"), state=Member.States.Pending.value
            )
            .values("network")
            .annotate(pending_members_count=Count("uid"))
            .values("pending_members_count")
        )

        manager_exists = Exists(Member.objects.filter(manager=OuterRef("pk")))

        member = (
            Member.objects.filter(uid=member_uid)
            .select_related("network", "user", "member_role", "member_role__role")
            .annotate(
                **{
                    "tasksExists": Count(todos.only("pk")[:1]),
                    "issuesExists": Count(issues.only("pk")[:1]),
                    "customerExists": Count(customers.only("pk")[:1]),
                    "active_members_count": Subquery(
                        active_members, output_field=IntegerField()
                    ),
                    "pending_membership_count": Subquery(
                        pending_members, output_field=IntegerField()
                    ),
                    "manager_exists": manager_exists,
                }
            )
            .annotate_for_user(self.user)
            .first()
        )

        if not member:
            raise ErrorBadRequest()

        if str(member.user.profile.uid) != str(username):
            raise ErrorPermissions()

        serializer = MemberSerializer(instance=member, network=network, user=self.user)
        data = serializer.data
        member_role = {}
        if member.member_role:
            member_role = member.member_role.role.summarized_for_user(member.user, member, lang=self.data.get("l"))
        member_role["info"] = member.role_details

        data["member_role"] = member_role

        data["start_day"] = member.start_day
        data["end_day"] = member.end_day

        data["followingCount"] = Relationship.objects.filter(
            network=network,
            status=RelationshipStatus.objects.following(),
            from_user=member.user,
            follow=True,
        ).count()
        data["followerCount"] = Relationship.objects.filter(
            network=network,
            status=RelationshipStatus.objects.following(),
            to_user=member.user,
            follow=True,
        ).count()
        if not self.user == member.user and member.member_role:
            data["fields"] = member.get_member_role_info(member.user)["fields"]
            if "my_relations" not in data["user"]:
                data["user"]["my_relations"] = {}
            following_relationship = Relationship.objects.filter(
                network=network,
                status=RelationshipStatus.objects.following(),
                from_user=self.user,
                to_user=member.user,
                follow=True,
            ).first()
            followed_relationship = Relationship.objects.filter(
                network=network,
                status=RelationshipStatus.objects.following(),
                from_user=member.user,
                to_user=self.user,
                follow=True,
            ).first()

            data["user"]["my_relations"]["following"] = (
                {
                    "uid": following_relationship.uid,
                    "state": following_relationship.state_slug,
                }
                if following_relationship
                else {}
            )
            data["user"]["my_relations"]["followed"] = (
                followed_relationship.state_slug if followed_relationship else False
            )
            data["user"]["my_relations"]["flagged"] = (
                Flag.objects.filter(user=self.user, content_uid=member.uid).first().uid
                if Flag.objects.filter(user=self.user, content_uid=member.uid).exists()
                else None
            )
        return Response(data, status=status.HTTP_200_OK)

    def put(self, request, username, member_uid):

        member = get_object_or_404(Member, pk=member_uid)
        member.delete_from_cache()
        old_role = member.role
        current_member_state = member.state
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        if (
            not self.user == member.user
            and self.user != member.network.admin
            and not Member.objects.filter(
                network=member.network, user=self.user, type=Member.Types.Admin.value
            )
        ):
            raise ErrorPermissions()
        # member_info = self.data.get('memberInfo', None)
        state = self.data.get("state", None)
        # member_id = self.data.get('member_id', None)
        code = self.data.get("sms_code", None)
        privacy_settings = self.data.get("privacy_settings", None)

        if code is not None:
            if member.verification_code != code:
                raise ErrorBadRequest(_("Invalid smsCode."))
            elif member.verification_expires < datetime.utcnow():
                raise ErrorBadRequest(
                    _("smsCode expired. Please request for a new code.")
                )

        # if member_id:
        #     if Member.objects.filter(member_id__iexact=member_id).exists():
        #         raise ErrorBadRequest(_("Member ID already used for another account."))
        #     else:
        #         member.member_id = member_id
        if state and state in ["active", "1", 1]:
            member.state = Member.States.Active.value
        elif state and state in ["pending", "0", 0]:
            member.state = Member.States.Pending.value
        member.save()

        # Role update view.
        role = self.data.get("role", None)
        if role is not None:
            try:
                role = Role.objects.get(slug=role)
            except:
                raise ErrorBadRequest(_("Bad slug for role %s") % role)
            if not member.member_role:
                member_role = MemberRole(role=role, content=member)
            else:
                member_role = member.member_role
                member_role.content = member
                member_role.role = role
            member_role.save()
            member.member_role = member_role

            # Role validation method goes here
            # if member.state != Member.States.Active.value:

            if role != old_role:
                if role.validation_method == Role.ValidationMethods.NONE.value:
                    member.state = Member.States.Active.value
                elif role.validation_method in [
                    Role.ValidationMethods.EMAIL.value,
                    Role.ValidationMethods.EMAIL_DOMAIN.value,
                ]:
                    member.state = Member.States.Pending.value
                elif role.validation_method == Role.ValidationMethods.CONFIRM.value:
                    member.state = Member.States.Pending.value
                elif role.validation_method == Role.ValidationMethods.PHONE.value:
                    member.state = Member.States.Pending.value
                elif role.slug == "external":
                    member.state = Member.States.Pending.value
            if member.user == member.network.admin:
                member.state = Member.States.Active.value

            member = update_role_details(member, role, self.data)
            member.formatted_role = role.summarized_for_user(member.user, member)[
                "formattedRole"
            ]

        if self.data.get("availability_status"):
            member.availability_status = self.data.get("availability_status")
            ActivityLog.create(
                member, [], type_slug="status_changed", text=member.availability_status
            )
            if member.network.status_change_notification:
                inappnotification_type = InAppNotificationType.objects.get(
                    slug="member-status-update"
                )
                member.create_inappnotifications(
                    inappnotification_type, user=member.user
                )

        if self.data.get("bio_line"):
            member.bio_line = self.data.get("bio_line")
        if self.data.get("apps_used"):
            member.apps_used = self.data.get("apps_used")
        workplace_today = self.data.get("workplace_today", None)
        if workplace_today:
            member.workplace_today = workplace_today
        if self.data.get("visibility"):
            visibility = self.data.get("visibility")
            if visibility in [True, 1, "1", "True", "true"]:
                member.visibility = True
            else:
                member.visibility = False
        if privacy_settings:
            member.privacy_settings = privacy_settings
        else:
            member.privacy_settings = None
        member.save()
        if member.state == Member.States.Active.value and not (
            current_member_state == Member.States.Active.value
        ):
            post = None
            if member.network.welcome and member.state == Member.States.Active.value:
                post = Post.create_welcome_post(member)
            inappnotification_type = InAppNotificationType.objects.get(
                slug="new-network-member"
            )
            if not InAppNotifications.objects.filter(
                content_type=ContentType.objects.get_for_model(Member),
                content_uid=member.uid,
                inappnotification_type=inappnotification_type,
            ).exists():
                member.create_inappnotifications(
                    inappnotification_type, user=member.user, post=post
                )

        member.user.profile.delete_from_cache()
        update_membership(str(member.uid))
        member.delete_from_cache()
        member.network.delete_from_cache()
        update_visible_users_with_member_creation.delay(str(member.uid), channel_uid=None)
        # member = Member.objects.get(uid=member.uid)
        serializer = MemberSerializer(
            instance=member, network=member.network, user=member.user
        )
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, username, member_uid):

        member = get_object_or_404(Member, pk=member_uid)
        user = member.user
        # network = member.network

        if not self.user.is_authenticated:
            raise ErrorPermissions()
        if not self.user == member.user:
            raise ErrorBadRequest()
        member.delete_from_cache()
        user.profile.delete_from_cache()
        member.deactivate()
        member.network.delete_from_cache()
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserMembershipListView(UserMembershipDetailView):
    """
    Lists all the network accounts of the account with given <uid>
    Also creates roles along with the membership if `role` is passed. See "alpha/roles/" for more info.

    query -- Filter memberships matching the query provided

    url: alpha/users/<username>/memberships/

    form: networks.forms.NetworkMemberForm
    """

    serializer_class = MemberListSerializer

    def filter_results(self, queryset):
        params = self.request.GET
        query = params.get("query", "")
        active_subscriptions = params.get("active_subscriptions")
        if query:
            queryset = queryset.textsearch(query)
        if active_subscriptions:
            network_uids = queryset.values_list("network_id", flat=True)
            active_network_uids = (
                NetworkCurrentPlan.objects.filter(network_id__in=network_uids)
                .filter(
                    Q(termination_date__isnull=True) | Q(trial_end__gte=datetime.now())
                )
                .values_list("network_id", flat=True)
            )
            queryset = queryset.filter(network_id__in=active_network_uids)
        return queryset

    def get(self, request, username):
        """This resource works with the list of Networks associated with a user"""

        if not self.user.is_authenticated:
            raise ErrorPermissions()
        from users.models import Profile

        profile = get_object_or_404(
            Profile.objects.only("user_id", "uid"), uid=username
        )
        user = profile.user_id

        active_members = (
            Member.objects.filter(
                network=OuterRef("network"), state=Member.States.Active.value
            )
            .values("network")
            .annotate(active_members_count=Count("pk"))
            .values("active_members_count")
        )

        pending_members = (
            Member.objects.filter(
                network=OuterRef("network"), state=Member.States.Pending.value
            )
            .values("network")
            .annotate(pending_members_count=Count("pk"))
            .values("pending_members_count")
        )
        # manager_exists = Member.objects.filter(manager_id=OuterRef("pk"),network=OuterRef("network"), network__state=Network.States.Active.value)
        manager_exists = Exists(Member.objects.filter(manager=OuterRef("pk")))

        queryset = Member.objects.filter(
            user_id=user, network__state=Network.States.Active.value
        )
        queryset = queryset.select_related(
            "member_role",
            "user",
            "member_role__role",
            "network",
            "network__admin",
            "network__logo",
            "network__logo__owner",
        ).annotate(
            **{
                "active_members_count": Subquery(active_members),
                "pending_membership_count": Subquery(pending_members),
                "manager_exists": manager_exists,
            }
        )

        queryset = self.filter_results(queryset)
        if self.user.is_authenticated:
            queryset = queryset.annotate_for_user(self.user)
        network_type = request.GET.get("network_type", None)
        if network_type and network_type in settings.CONFIGURATIONS:
            network_type = settings.CONFIGURATIONS[network_type]["value"]
        else:
            network_type = None
        if self.network:
            queryset = queryset.filter(network=self.network)
        if network_type:
            queryset = queryset.filter(network__network_type=network_type)
        queryset = queryset.order_by("-joined")
        return self.paginate(queryset)

    def post(self, request, username):
        # profile_data = None
        role = None
        # work = None
        # education = None
        # content = None
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network_uid = self.data.get("network", None)
        role = self.data.get("role")
        state = self.data.get("state", None)
        apps_used = self.data.get("apps_used")
        # work = self.data.get('work')
        privacy_settings = self.data.get("privacy_settings", None)
        if role is not None:
            try:
                role = Role.objects.get(slug=role)
            except:
                raise ErrorBadRequest(_("Bad slug for role %s") % role)

        # if education is not None:
        #     try:
        #         content = Education.objects.get(uid=education)
        #     except:
        #         raise ErrorBadRequest(_("Invalid value %s for education") % education)

        # if work is not None:
        #     try:
        #         content = Work.objects.get(uid=work)
        #     except:
        #         raise ErrorBadRequest(_("Invalid value %s for work") % work)

        if not network_uid:
            raise ErrorBadRequest(_("Network is required"))
        try:
            network = get_object_or_404(Network, uid=network_uid)
        except:
            return Response("Network not found", status=status.HTTP_404_NOT_FOUND)

        if not Member.objects.filter(user=self.user, network=network).exists():
            form = NetworkMemberForm(self.data)
            if form.is_valid():
                member = form.save()
                member.user = self.user
                if (
                    member.network.api_request_state
                    == Network.ApiRequestStates.Invite_Only.value
                ):
                    if role.slug == "external":
                        member.state = Member.States.Active.value
                    else:
                        member.state = Member.States.Pending.value
                member.save()

                if state and state in ["active", "1", 1]:
                    member.state = Member.States.Active.value
                elif state and state in ["pending", "0", 0]:
                    member.state = Member.States.Pending.value

                # Creating member role
                if role is not None:
                    member_role = MemberRole(role=role, content=member)
                    member_role.save()
                    member.member_role = member_role
                    member.save()
                    member.set_notification_controls

                    # Role validation method goes here
                    # if not state:
                    if role.validation_method == Role.ValidationMethods.NONE.value:
                        member.state = Member.States.Active.value
                    elif role.validation_method in [
                        Role.ValidationMethods.EMAIL.value,
                        Role.ValidationMethods.EMAIL_DOMAIN.value,
                    ]:
                        member.state = Member.States.Pending.value
                    elif role.validation_method == Role.ValidationMethods.CONFIRM.value:
                        member.state = Member.States.Pending.value
                    elif role.validation_method == Role.ValidationMethods.PHONE.value:
                        member.state = Member.States.Pending.value
                    elif role.slug == "external":
                        member.state = Member.States.Pending.value
                    if member.user == member.network.admin:
                        member.state = Member.States.Active.value

                    member.user.profile.delete_from_cache()
                    folder = Folder.objects.get_or_create(
                        name=_("My Favorites"),
                        network=member.network,
                        user=member.user,
                        collaboration=False,
                        visible=False,
                    )[0]
                    folder.save()
                    member.folder = folder
                    todolist = Folder.objects.get_or_create(
                        name=_("My Todo List"),
                        network=member.network,
                        status_post=False,
                        repeat_cycle=Folder.RepeatCycles.DAILY.value,
                        user=member.user,
                        collaboration=False,
                        visible=False,
                        issue_collection=True,
                        collection_type=Folder.CollectionTypes.TODOLIST.value,
                    )[0]
                    todolist.save()
                    # Post.create_todolist_post(todolist)
                    member.todolist = todolist
                    member.save()
                    todo_uids = [
                        "78dddd27-58d6-410e-824d-7add58aa1cf7",
                        "b92b9ac9-6911-44fd-a72b-cfe7a168b872",
                        "c3755416-f8b0-4c02-89ae-a1b5cf8aa93c",
                        "ac0032c6-81ef-495b-87a7-1d2e8608cc89",
                    ]
                    for todo in ToDo.objects.filter(uid__in=todo_uids):
                        todo.pk = None
                        todo.save()
                        todo.folder = todolist
                        todo.saved_from = "networks/views/members/ln:566"
                        todo.save()
                    member.todolist = todolist
                    if privacy_settings:
                        member.privacy_settings = privacy_settings
                    else:
                        member.privacy_settings = None
                    if apps_used:
                        member.apps_used = apps_used
                    member.save()

                    if not state and member.user == network.admin:
                        member.state = Member.States.Active.value

                    network_availability_statuses = (
                        member.network.availability_choices.all().first()
                    )
                    default_availability = _(
                        getattr(network_availability_statuses, "name", "")
                    )
                    member.availability_status = self.data.get(
                        "availability_status", default_availability
                    )
                    member.save()
                    member = update_role_details(member, role, self.data)
                    member.formatted_role = role.summarized_for_user(
                        member.user, member
                    )["formattedRole"]
                    member.save()

                # check inviatation exists for this user
                if Invite.objects.filter(
                    user__isnull=True,
                    method_value=member.user.profile.uid,
                    context_id=member.network_id,
                    context=Invite.ContextTypes.NETWORK.value,
                    state=Invite.States.ACTIVE.value,
                ).exists():
                    Invite.objects.filter(
                        user__isnull=True,
                        method_value=member.user.profile.uid,
                        context_id=member.network_id,
                        context=Invite.ContextTypes.NETWORK.value,
                        state=Invite.States.ACTIVE.value,
                    ).update(user=member.user)

                if Invite.objects.filter(
                    user=member.user,
                    context_id=member.network_id,
                    context=Invite.ContextTypes.NETWORK.value,
                    state=Invite.States.ACTIVE.value,
                ).exists():

                    invite = (
                        Invite.objects.filter(
                            user=member.user,
                            context_id=member.network_id,
                            context=Invite.ContextTypes.NETWORK.value,
                            state=Invite.States.ACTIVE.value,
                        )
                        .order_by("created")
                        .first()
                    )

                    if (
                        invite
                        and member.network.reward_trigger.filter(
                            slug="network-invite"
                        ).exists()
                    ):
                        reward_trigger = RewardTrigger.objects.get(
                            slug="network-invite"
                        )
                        Reward.assign_to_user(
                            user=invite.invited_user,
                            context=member.network,
                            reward_trigger=reward_trigger,
                        )

                    if Member.objects.filter(
                        user=invite.invited_user, network=member.network
                    ).exists():
                        member.referred_object = Member.objects.filter(
                            user=invite.invited_user, network=member.network
                        ).first()
                        member.save()
                    Invite.objects.filter(
                        user=member.user,
                        context_id=member.network_id,
                        context=Invite.ContextTypes.NETWORK.value,
                        state=Invite.States.ACTIVE.value,
                    ).update(state=Invite.States.ARCHIVED.value)
                if member.network.points_earning:
                    if RewardTrigger.objects.filter(
                        context_uid=str(member.network.uid),
                        trigger="network-join",
                        context=RewardTrigger.Contexts.NETWORK.value,
                    ).exists():
                        reward_trigger = RewardTrigger.objects.filter(
                            context_uid=str(member.network.uid),
                            trigger="network-join",
                            context=RewardTrigger.Contexts.NETWORK.value,
                        ).first()
                        Reward.assign_to_user(
                            user=member.user,
                            reward_trigger=reward_trigger,
                            context=RewardTrigger.Contexts.NETWORK.value,
                            member=member,
                            condition_table=member,
                        )
                post = None
                if network.welcome and member.state == Member.States.Active.value:
                    post = Post.create_welcome_post(member)
                if member.state == Member.States.Active.value:
                    inappnotification_type = InAppNotificationType.objects.get(
                        slug="new-network-member"
                    )
                    if not InAppNotifications.objects.filter(
                        content_type=ContentType.objects.get_for_model(Member),
                        content_uid=member.uid,
                        inappnotification_type=inappnotification_type,
                    ).exists():
                        member.create_inappnotifications(
                            inappnotification_type, user=self.user, post=post
                        )
                elif member.state == Member.States.Pending.value:
                    inappnotification_type = InAppNotificationType.objects.get(
                        slug="new-member-request"
                    )
                    member.create_inappnotifications(
                        inappnotification_type, user=self.user, post=post
                    )

                member.delete_from_cache()
                member.user.profile.delete_from_cache()
                update_membership.delay(str(member.uid))
                member.network.delete_from_cache()
                update_visible_users_with_member_creation.delay(
                    str(member.uid), channel_uid=None
                )
                serializer = MemberSerializer(
                    instance=member, network=member.network, user=member.user
                )
                if not network.plan_quotas:
                    network.plan_quotas = {}
                network.plan_quotas["number_of_admins"] = Member.objects.filter(
                    network=network
                ).count()
                network.save()
                return Response(serializer.data, status=status.HTTP_201_CREATED)
            else:
                raise ErrorBadRequest(form.errors)
        else:
            member = Member.objects.filter(user=self.user, network=network).first()
            serializer = MemberSerializer(
                instance=member, network=member.network, user=member.user
            )
            return Response(serializer.data, status=status.HTTP_201_CREATED)


class MembershipReVerification(BaseView):
    """
    Allows user to request verification email link or sms code again

    Post Parameters:
    -- phone
    -- email
    """

    fields = [
        {
            "name": "phone",
            "required": False,
            "description": "Phone",
            "schema": coreschema.String(),
        },
        {
            "name": "email",
            "required": False,
            "description": "Email",
            "schema": coreschema.String(),
        },
    ]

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

    serializer_class = MemberSerializer

    def post(self, request, membership_uid):

        # Load the resource
        member = get_object_or_404(Member, uid=membership_uid)
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        if self.user != member.user:
            raise ErrorPermissions()

        phone = self.data.get("phone", None)
        email = self.data.get("email", None)
        role = member.member_role.role if member.member_role else None
        if role is None:
            raise ErrorBadRequest(_("Member has no proper Role associiated with"))
        else:
            if role.validation_method in [
                Role.ValidationMethods.EMAIL.value,
                Role.ValidationMethods.EMAIL_DOMAIN.value,
            ]:
                if email is None:
                    raise ErrorBadRequest(_("Please email in request"))
                else:
                    if (
                        email
                        and Member.objects.filter(
                            network=member.network, verification_email=email
                        )
                        .exclude(uid=member.uid)
                        .exists()
                    ):
                        raise ErrorBadRequest(
                            _(
                                "This email is already associated with another user. Please try another email."
                            )
                        )
                    if not validate_email(email):
                        raise ErrorBadRequest(
                            _(
                                "Please provide a valid email adddress. (validation failed)"
                            )
                        )
                    verification_code = str(randint(100000, 999999))
                    # current_site = Site.objects.get_current()
                    verify_link = (
                        "https://api.peerbie.com/alpha/membership_verification/?code=%s&member_uid=%s&email=%s"
                        % (verification_code, str(member.uid), email)
                    )
                    language = None
                    email_domain = email.split("@")[1]
                    if (
                        member.network.api_request_state
                        != Network.ApiRequestStates.Invite_Only.value
                    ):
                        if (
                            member.network.validation_value
                            and email_domain not in member.network.validation_value
                        ):
                            raise ErrorBadRequest(
                                _(
                                    "Provided email doesn't match with network validation value."
                                )
                            )
                    from django.utils import translation
                    from django.utils.safestring import mark_safe

                    if self.user.profile.country:
                        language = self.user.profile.country.default_locale
                        if language:
                            translation.activate(language.code)
                    elif self.user.profile.language:
                        language = member.user.profile.language.code
                        translation.activate(language)
                    if language == "tr":
                        peerbie_url = "https://tr.peerbie.com/"
                    else:
                        peerbie_url = '"https://peerbie.com/'
                    context = {
                        "subject": _("Membership, email verification"),
                        "full_name": _("Hi %(fullname)s ")
                        % {"fullname": member.user.profile.get_full_name},
                        "welcome_to": _("Welcome to %(network_name)s")
                        % {"network_name": member.network.formatted_name},
                        "recieved_request": _(
                            "We received your request to join the network %(network_name)s "
                        )
                        % {"network_name": member.network.formatted_name},
                        "confirm_text": _(
                            "Please confirm your email address by clicking on the button below"
                        ),
                        "confirm": _("Click here to confirm"),
                        "thanks": _("- Thanks"),
                        "find_more": _(
                            "By the way if you're wondering where you can find more of this"
                        ),
                        "visit": mark_safe(
                            _("visit %(peerbie_url)s ") % {"peerbie_url": ""}
                        ),
                        "peerbie_url": peerbie_url,
                        "verification_link": verify_link,
                        "footer": _("Sent by %(network)s app %(email)s ")
                        % {"network": member.network.formatted_name, "email": settings.DEFAULT_FROM_EMAIL},
                    }
                    membership_verification_email.delay(
                        context, email, str(member.network_id)
                    )
                    member.verification_expires = datetime.utcnow() + timedelta(
                        minutes=15
                    )
                    member.verification_code = verification_code
                    member.verification_email = email
                    member.save()
                    member.delete_from_cache()
                    member.user.profile.delete_from_cache()
                    # print (verify_link)
                    return Response(
                        {
                            "status": "success",
                            "verificationCode": "%s" % str(member.verification_code),
                            "validatePeriod": 15,
                        },
                        status=status.HTTP_200_OK,
                    )
            elif role.validation_method == Role.ValidationMethods.PHONE.value:
                if phone is not None:
                    verification_code = str(randint(100000, 999999))
                    message = (
                        _("Verification code is  %s for your signup request on PeerBie")
                        % verification_code
                    )
                    result = membership_verification_sms(message, phone)
                    member.verification_expires = datetime.utcnow() + timedelta(
                        minutes=15
                    )
                    member.verification_code = verification_code
                    member.save()
                    member.delete_from_cache()
                    member.user.profile.delete_from_cache()
                    return Response(
                        {
                            "status": result["status"],
                            "verificationCode": "%s" % str(member.verification_code),
                            "validatePeriod": 15,
                            "message": result["message"],
                        },
                        status=status.HTTP_200_OK,
                    )
                else:
                    raise ErrorBadRequest(
                        _("You need to provide a valid phone number.")
                    )
        return Response(
            {"status": "success", "message": "validation method not applicable"},
            status=status.HTTP_400_BAD_REQUEST,
        )


class MembershipVerification(GenericView):
    initial = {"key": "value"}
    template_name = "membership_verification.html"

    @method_decorator(csrf_exempt)
    def dispatch(self, request, *args, **kwargs):
        lang = request.GET.get("l") or request.POST.get("l")
        if lang:
            translation.activate(lang)
        return super(MembershipVerification, self).dispatch(request, *args, **kwargs)

    # def get(self, request, *args, **kwargs):
    #     return render(request, self.template_name, {'success': False})

    def get(self, request, *args, **kwargs):
        # url = request.META['HTTP_REFERER']
        # code = parse_qs(urlparse(url).query).get('code')
        # member_uid = parse_qs(urlparse(url).query).get('member_uid')
        # email = parse_qs(urlparse(url).query).get('email')
        code = request.GET.get("code")
        member_uid = request.GET.get("member_uid")
        email = request.GET.get("email", None)

        from user_agents import parse

        agent = parse(request.META.get("HTTP_USER_AGENT", ""))
        message = None
        verified = False
        if not code or not member_uid:
            message = _("Sorry, Invalid request")
            success = True
        else:
            code = code[0] if isinstance(code, list) else code
            member_uid = member_uid[0] if isinstance(member_uid, list) else member_uid

        # data = request.POST.copy()
        # username = data.get('username', None)
        # if username is None:
        #     success = True
        #     message = _("Username is required.")
        # password = data.get('password', None)
        # if password is None:
        #     success = True
        #     message = _("Password is required.")
        # if not User.objects.filter(username=username).exists():
        #     success = True
        #     message = _("Sorry, Unable to find corresponding user with this username.")
        # else:
        #     user = User.objects.filter(username=username)[0]
        #     if not user.check_password(password):
        #         success = True
        #         message = _("Sorry, Incorrect password.")
        url = None

        if not Member.objects.filter(uid=member_uid, verification_code=code).exists():
            success = True
            message = _("Sorry, Invalid request.")
        else:
            member = Member.objects.get(uid=member_uid)
            # Set invite status to accepted
            # member.invite_status = Member.InviteStatus.Invited.value
            # member.save()
            # if member.user != user:
            #     success = True
            #     message = _("Sorry, Invalid User")
            # else:
            #     if member.verification_expires < datetime.utcnow():
            #         success = True
            #         message = _("Sorry, Link expired.")
            #     else:
            success = True
            message = _("Your request has been successfully processed")
            verified = True
            from networks.tasks import (
                verify_member,
                # send_welcome_mail,
                mark_member_invited,
            )

            mark_member_invited.delay(member_uid)
            # if member and member.user and member.user.email:
            #     lang = request.GET.get("l") or request.POST.get("l")
            #     email = email or member.user.email
            #     send_welcome_mail.delay(email, lang)
            verify_member.delay(member_uid)
            if agent.is_mobile:
                url = member.network.app_url or settings.WEB_URL
            else:
                url = settings.WEB_URL
        # request_format = data.get('format')
        result = {
            "success": success,
            "message": message,
            "url": url,
            "verified": verified,
        }

        # if request_format == 'json':
        #     return HttpResponse(json.dumps(result))
        return render(request, self.template_name, result)


class MembershipDetailView(BaseView):
    """
    Get the details of the member with member_id.
    Allows network admin to change state of member

    url: alpha/networks/<network_uid>/members/<member_id>/
    """

    fields = [
        {
            "name": "type",
            "required": False,
            "description": "Type",
            "schema": coreschema.String(),
        },
        {
            "name": "state",
            "required": False,
            "description": "Channel",
            "schema": coreschema.String(),
        },
    ]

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

    serializer_class = MemberSerializer

    def load_and_check_ownership(self, network_uid, member_uid):
        """
        Loads database objects and checks ownership.
        """
        member = (
            Member.objects.filter(uid=member_uid).annotate_for_user(self.user).first()
        )
        if not member:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        if (
            not self.user == member.user
            and self.user != member.network.admin
            and not Member.objects.filter(
                network=member.network, user=self.user, type=Member.Types.Admin.value
            )
        ):
            raise ErrorPermissions()
        return (network, member)

    def get(self, request, network_uid, member_uid):

        network, member = self.load_and_check_ownership(network_uid, member_uid)
        member.delete_from_cache()
        serializer = MemberSerializer(
            instance=member, network=self.network, user=self.user
        )
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, network_uid, member_uid):

        # if self.access_level == self.AccessLevels.NETWORK:
        network, member = self.load_and_check_ownership(network_uid, member_uid)
        current_member_state = member.state
        state = self.data.get("state", None)
        type = self.data.get("type", 0)
        if type == "admin":
            member.type = Member.Types.Admin.value
        elif type == "lead":
            member.type = Member.Types.Lead.value
        elif type == "normal":
            member.type = Member.Types.Normal.value

        if state == "inactive":
            # denied_reason = self.data.get('deniedReason', None)
            # member.denied_reason = denied_reason
            member.save()
            welcome_post = PostAttachment.objects.filter(
                member=member, post__welcome_post=True
            ).first()
            if welcome_post:
                welcome_post.post.delete_from_cache()
                welcome_post.post.delete()
            member.delete_from_cache()
            member.deactivate()
            member.network.delete_from_cache()
            # if member.user.profile.startup_uid and str(member.network.uid) == str(member.user.profile.startup_uid):
            #     member.user.profile.startup_type = None
            #     member.user.profile.startup_uid = None
            #     member.user.profile.save()
            # network.delete_from_cache()
            # serializer = MemberSerializer(instance=member, network=self.network, user=self.user).data
            return Response({"status": "Member deactivated"}, status=status.HTTP_200_OK)

        else:
            if state == "active":
                member.activate()
                post = None
                if (
                    network.welcome
                    and member.state == Member.States.Active.value
                    and not current_member_state == Member.States.Active.value
                ):
                    post = Post.create_welcome_post(member)
                network.delete_from_cache()
                inappnotification_type = InAppNotificationType.objects.get(
                    slug="new-network-member"
                )
                if not InAppNotifications.objects.filter(
                    content_type=ContentType.objects.get_for_model(Member),
                    content_uid=member.uid,
                    inappnotification_type=inappnotification_type,
                ).exists():
                    member.create_inappnotifications(
                        inappnotification_type,
                        user=member.user,
                        send_notification_flag=True,
                        post=post,
                    )

            member.delete_from_cache()
            member.user.profile.delete_from_cache()
            serializer = MemberSerializer(
                instance=member, network=member.network, user=member.user
            )
            return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, network_uid, member_uid):
        # status = 'failed'
        network, member = self.load_and_check_ownership(network_uid, member_uid)
        # if self.user == network.admin:
        user = member.user
        inappnotification_type = InAppNotificationType.objects.get(
            slug="member-termination"
        )
        welcome_post = PostAttachment.objects.filter(
            member=member, post__welcome_post=True
        ).first()
        if welcome_post:
            welcome_post.post.delete_from_cache()
            welcome_post.post.delete()
        member.create_inappnotifications(inappnotification_type, user=self.user)
        user.profile.delete_from_cache()
        member.delete_from_cache()
        member.deactivate()
        member.network.delete_from_cache()
        # Member.objects.filter(network=network, user=user).delete()
        if user.profile.startup_uid and str(network.uid) == str(
            user.profile.startup_uid
        ):
            user.profile.startup_type = None
            user.profile.startup_uid = None
            user.profile.save()
        # status = 'success'
        return Response(status=status.HTTP_204_NO_CONTENT)


class MembershipPrivacyListView(BaseView):
    """
    Lists all the members of the network with given network uid.

    lastLogin -- Filter members who had loged in within the days provided.
    query -- Filter members matching the query provided
    filter -- Filter members with given state (active|pending|inactive)
    verified -- Filter members with validated profile
    sorting -- Sorts the queryset according to the value provided.

    url: alpha/networks/<network_uid>/members/<privacy_slug>/

    form: users.forms.ExternalUserSignupForm

    """

    serializer_class = MemberBaseSerializer

    def get(self, request, network_uid, privacy_key):
        """Returns a list of Members associated with a Network"""

        network = get_object_or_404(
            Network.objects.only("uid", "admin"), uid=network_uid
        )
        self._network = network

        if not self.user.is_authenticated:
            raise ErrorPermissions()
        queryset = Member.objects.filter(network=network, visibility=True)
        member = Member.objects.filter(network=network, user=self.user).first()

        if (self.user.id == network.admin_id) or (
            member and member.type == Member.Types.Admin.value
        ):
            admin_member = True
            queryset = queryset.filter(
                state__in=[Member.States.Active.value, Member.States.Pending.value]
            )
        else:
            admin_member = False
            queryset = queryset.filter(state=Member.States.Active.value)

        if member and member.role and member.role.slug == "external":
            channel_uids = ChannelMember.objects.filter(member=member).values_list(
                "channel_id", flat=True
            )
            member_uids = ChannelMember.objects.filter(
                channel_id__in=channel_uids
            ).values_list("member_id", flat=True)
            queryset = queryset.filter(uid__in=member_uids)
        else:
            if not admin_member or request.GET.get("external_members"):
                queryset = queryset.exclude(member_role__role__slug="external")

        queryset = queryset.select_related()
        queryset = get_privacy_settings_filtered_results(member, queryset, privacy_key)
        if self.user.is_authenticated:
            queryset = queryset.annotate_for_user(self.user)
        # return self.paginate(queryset)
        serializer = MemberBaseSerializer(
            queryset, network=member.network, user=member.user, many=True
        )
        return Response(serializer.data, status=status.HTTP_200_OK)


class UserMembershipsView(BaseView):

    serializer_class = MemberListSerializer

    def get(self, request):
        if self.user.is_authenticated:
            queryset = Member.objects.filter(
                user_id=self.user.id, network__state=Network.States.Active.value
            )
            queryset = queryset.select_related("member_role", "user")
            queryset = queryset.annotate_for_user(self.user)
            queryset = queryset.order_by("-joined")
            return Response(
                [
                    {"id": member.network_id, "name": member.network.name}
                    for member in queryset
                ],
                status=status.HTTP_200_OK,
            )

        return Response({}, status=status.HTTP_200_OK)


class ActivityLogListView(BaseView):

    serializer_class = ActivityLogSerializer

    def get(self, request, member_uid):
        member = get_object_or_404(Member, pk=member_uid)
        # if self.user != member.user or (member.manager and member.manager.user != self.user):
        #     raise ErrorPermissions()
        queryset = ActivityLog.objects.filter(member=member).order_by("-created")
        return self.paginate(queryset)


class MemberPointListView(BaseView):

    serializer_class = RewardBaseSerializer

    def get(self, request, member_uid):
        member = get_object_or_404(Member, pk=member_uid)
        # if self.user != member.user or (member.manager and member.manager.user != self.user):
        #     raise ErrorPermissions()
        queryset = Reward.objects.filter(member=member).order_by("-created")

        if "date" in self.request.GET:
            created_date = dparser.parse(self.request.GET.get("date"), fuzzy=True)
            queryset = queryset.filter(created__date=created_date.date())
        return self.paginate(queryset)


class ZapMembersListView(BaseView):
    permission_classes = (AllowAny,)

    serializer_class = MemberBaseSerializer

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network).first()
        data = {'availability_status': 'Available',
                'email': 'albatotesting@peerbie.com',
                'first_name': 'Albato',
                'formatted_role': 'Employee-Operations-this month-Albato Integration',
                'images': [],
                'last_name': 'Testing',
                'manager': False,
                'name': 'Albato Testing',
                'paid': False,
                'primary_role': 'Albato Integration',
                'privacy_settings': None,
                'uid': '6d3da77d-159c-4b35-b1f5-e6d07d0c2a05',
                'userId': 11618,
                'username': '981afbf5-15a7-4f62-b91d-d9202098c3cf'}
        if member:
            data = MemberListSerializer(member, network=network).data
        return Response({"eventType": "Start Day", "object": data, "network": network_uid}, status=status.HTTP_201_CREATED)


class AddAgentMemberView(BaseView):
    """
    Allows network admin to add an AI agent as a member of the network.
    """

    serializer_class = MemberSerializer

    def post(self, request, network_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        network = get_object_or_404(Network, uid=network_uid)
        
        if (not self.user.id == network.admin_id) and not (
            self.member and self.member.type == Member.Types.Admin.value
        ):
            raise ErrorPermissions()

        data = self.data.copy()
        agent_user = User.objects.filter(
            profile__is_ai_agent=True, profile__uid=data.get("username")
        ).first()

        if not agent_user:
            raise ErrorBadRequest(_("AI agent user not found."))
        
        if Member.objects.filter(user=agent_user, network=network).exists():
            raise ErrorBadRequest(_("This AI agent is already a member of the network."))
        
        member = Member(user=agent_user, network=network, state=Member.States.Active.value)

        if NetworkRole.objects.filter(
            network=network,
            role__network_type=network.network_type,
            role__default_role=True,
        ).exists():
            role = (
                NetworkRole.objects.filter(
                    network=network,
                    role__network_type=network.network_type,
                    role__default_role=True,
                )
                .first()
                .role
            )
            member_role = MemberRole(role=role, content=member)
            member_role.save()
            member.member_role = member_role

            member.save()

            data = {
                "department": self.data.get("department","69f66ae0-350c-408f-a5cd-6a3a01a4ff32"),
                "start": datetime.now().year,
                "title": self.data.get("title", "Social Media Content Writer"),
                "manager": self.data.get("manager","0d7d7fe5-ef7b-4fb9-842f-79cd90c2b002"),
                "role": self.data.get("role","employee"),
                "network": network_uid,
            }
            member = update_role_details(member, role, data)
            member.formatted_role = role.summarized_for_user(
                member.user, member
            )["formattedRole"]
        member.workplace_today = "Office"
        member.save()
        member.delete_from_cache()
        network.delete_from_cache()

        serializer = MemberSerializer(
            instance=member, network=network, user=agent_user
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class AIAgentsMemberListView(BaseView):
    """
    API to get the list of AI agents available in the system.
    """

    serializer_class = AgentProfileSerializer

    def get(self, request, network_uid):
        """Get the list of  user types defined in the system."""
        queryset = Profile.objects.filter(is_ai_agent=True, ai_agent_config__isnull=False)
        network = Network.objects.filter(uid=network_uid).first()
        member = Member.objects.filter(network=network, user=request.user).first()
        if not member:
            raise ErrorPermissions()
        members = Member.objects.filter(network=network, user__in=queryset.values_list("user", flat=True))
        queryset = queryset.filter(user__in=members.values_list("user", flat=True))

        workflow_agent = self.data.get("workflow_agent", False)
        if workflow_agent:
            queryset = queryset.filter(ai_agent_config__workflow_agent=True)
        return self.paginate(queryset)


class NetworkMemberSummaryView(BaseView):
    """
    API to get the summary of members in a network.
    """

    def get(self, request, network_uid):
        """Get the summary of members in the network."""
        from folders.models import ToDoList

        network = get_object_or_404(Network, uid=network_uid)
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        
        # 1. Tasks assigned to the member in each project
        # We look for ToDo items assigned to the user, in the current network.
        # We filter for active statuses (OPEN, IN_PROGRESS).
        # We group them by project.

        assigned_conditions = [Q(assignee=self.user)]
        assigned_conditions.append(Q(assignee=None, user=self.user))
        assigned_conditions = reduce(lambda a, b: a | b, assigned_conditions)
        
        tasks_qs = ToDo.objects.filter(
            network=network,
            status__in=[ToDo.Status.OPEN.value, ToDo.Status.IN_PROGRESS.value]
        ).filter(assigned_conditions).select_related('project')
        created_date = datetime.now().date()
        today_tasks_qs = tasks_qs.filter(
            Q(from_time__date__lte=created_date, to_time__date__gte=created_date)
            | Q(in_progress_date__date=created_date)
        )

        today = date.today()
        upcoming_tasks_qs = tasks_qs.filter(
            Q(status=ToDo.Status.OPEN.value) & Q(to_time__date__gt=today)
        )
        
        active_tasks_by_project = {}
        no_project_key = "no_project"
        tasks = {"today": [], "upcoming": []}
        for task in today_tasks_qs:
            if task.project:
                proj_id = str(task.project.uid)
                proj_name = task.project.name
            else:
                proj_id = no_project_key
                proj_name = _("No Project")
            
            if proj_id not in active_tasks_by_project:
                active_tasks_by_project[proj_id] = {
                    "project_uid": proj_id if proj_id != no_project_key else None,
                    "project_name": proj_name,
                    "tasks": []
                }
            
            active_tasks_by_project[proj_id]["tasks"].append({
                "uid": str(task.uid),
                "title": task.title,
                "status": task.status_label,
                "priority": task.priority_label,
                "created": task.created,
                "post_uid": task.post_uid,
            })

        tasks["today"] = list(active_tasks_by_project.values())
        active_tasks_by_project = {}
        for task in upcoming_tasks_qs:
            if task.project:
                proj_id = str(task.project.uid)
                proj_name = task.project.name
            else:
                proj_id = no_project_key
                proj_name = _("No Project")
            
            if proj_id not in active_tasks_by_project:
                active_tasks_by_project[proj_id] = {
                    "project_uid": proj_id if proj_id != no_project_key else None,
                    "project_name": proj_name,
                    "tasks": []
                }
            
            active_tasks_by_project[proj_id]["tasks"].append({
                "uid": str(task.uid),
                "title": task.title,
                "status": task.status_label,
                "priority": task.priority_label,
                "created": task.created,
                "post_uid": task.post_uid,
            })
        tasks["upcoming"] = list(active_tasks_by_project.values())

        # 2. Meetings of the member (Today)
        # Post type MEETING. User is author or in mentioned_users (attendees).
        # Filter for today.
        
        today_min = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        today_max = today_min + timedelta(days=1)
        
        meetings_qs = Post.objects.filter(
            network=network,
            type=Post.Types.MEETING.value,
            starts__range=(today_min, today_max)
        ).filter(
            Q(author=self.user) | Q(mentioned_users=self.user)
        ).distinct().order_by('starts')

        todays_meetings = []
        for meeting in meetings_qs:
            todays_meetings.append({
                "uid": str(meeting.uid),
                "title": meeting.title,
                "starts": meeting.starts,
                "ends": meeting.ends,
                "duration": meeting.duration,
                "meeting_status": Post.MeetingStatus.to_slug(meeting.meeting_status) if meeting.meeting_status else None
            })

        # 3. Mentions of the member in comments or posts in the last 2 days
        recent_threshold = datetime.now() - timedelta(days=2)
        
        # Post mentions
        mentioned_posts = Post.objects.filter(
            network=network,
            mentioned_users=self.user,
            created__gte=recent_threshold
        ).select_related('author').only('uid', 'title', 'body', 'created', 'author', 'type')

        # Comment mentions
        mentioned_comments = Comment.objects.filter(
            network=network,
            mentioned_users=self.user,
            created__gte=recent_threshold
        ).select_related('user', 'post').only('uid', 'text', 'created', 'user', 'post')

        mentions_list = []
        
        for p in mentioned_posts:
            mentions_list.append({
                "type": "post",
                "uid": str(p.uid),
                "content": p.title or p.body, # Post might use title or body
                "created": p.created,
                "author": {
                    "uid": str(p.author.id),
                    "name": p.author.get_full_name() or p.author.username
                },
                "post_type": Post.Types.to_slug(p.type)
            })
            
        for c in mentioned_comments:
            mentions_list.append({
                "type": "comment",
                "uid": str(c.uid),
                "content": c.text,
                "created": c.created,
                "author": {
                    "uid": str(c.user.id),
                    "name": c.user.get_full_name() or c.user.username
                },
                "parent_post_uid": str(c.post.uid) if c.post else None
            })
            
        # Sort combined list by created date desc
        mentions_list.sort(key=lambda x: x['created'], reverse=True)


        # Team list
        queryset = ToDoList.active_objects.filter(
            network=network,
            issue_collection=True,
            visible_users__contains=[self.user.id],
            visible=True,
        )
        queryset = queryset.exclude(~Q(user=self.user)) | queryset.filter(
            ~Q(user=self.user)
        ).filter(visible=True, collaboration=True)

        queryset = queryset.select_related(
            "uid", "name"
        ).distinct()

        channels = ChannelMember.objects.filter(
            channel__network=network,
            member__user=self.user,
        ).select_related(
            "channel__uid", "channel__name"
        ).distinct()

        summary = {
            "todays_tasks": tasks["today"],
            "upcoming_tasks": tasks["upcoming"],
            "todays_meetings": todays_meetings,
            "mentions": mentions_list,
            "user_name": self.user.get_full_name() or self.user.username,
            "role": member.formatted_role,
            "teams_for_task_creation": list(queryset.values("uid", "name")),
            "teams_for_analysis": list(channels.values("channel__uid", "channel__name")),
            "profile_uid": self.user.profile.uid,
            "workspace_name": network.name,
            "workspace_uid": network.uid,
        }

        return Response(summary, status=status.HTTP_200_OK)