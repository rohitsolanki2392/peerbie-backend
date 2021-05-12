import ast
from random import randint
from datetime import datetime, timedelta
from validate_email import validate_email

from django.utils import translation
from django.views.decorators.csrf import csrf_exempt
from django.utils.translation import ugettext as _
from django.shortcuts import get_object_or_404, render
from django.db.models import Q
from django.contrib.contenttypes.models import ContentType
from django.contrib.auth.models import User
from django.conf import settings
from django.views.generic import View as GenericView
from django.utils.decorators import method_decorator

from rest_framework.response import Response
from rest_framework import status

from api.views import BaseView
from api.exceptions import ErrorPermissions, ErrorBadRequest

from notifications.models import InAppNotifications, InAppNotificationType
from posts.models import Post, PostAttachment
from network_settings.models import Role, MemberRole, SubscriptionTemplate
from generic.models import Invite, Flag
from relationships.models import RelationshipStatus, Relationship
from folders.models import Folder
from issues.models import ToDo

from ..models import filterable_roles, Member, Channel, ChannelMember, Network
from ..forms import NetworkMemberForm
from ..tasks import membership_verification_email, membership_verification_sms, update_membership
from payments.models import Reward, RewardTrigger, Transaction  # , DailyPoints
from networks.serializers import MemberSerializer, MemberListSerializer
from utils.helpers import update_role_details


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

    serializer_class = MemberSerializer

    def filter_results(self, queryset, member=None):
        params = self.request.GET
        similar_to_member_filters = []
        if member and member.role_details:
            similar_to_member_filters = list(member.role_details.keys())
        filter_name = params.get('filter', '')
        last_login = params['lastLogin'] if params.get('lastLogin', False) else params.get('lastlogin', None)
        if filter_name == 'active':
            queryset = queryset.filter(state=Member.States.Active.value)
        elif filter_name == 'pending':
            queryset = queryset.filter(state=Member.States.Pending.value)
        elif filter_name == 'inactive':
            queryset = queryset.filter(state=Member.States.Denied.value)
        elif filter_name:
            raise ErrorBadRequest(_("Invalid filter %s") % filter_name)

        if params.get('status', None):
            queryset = queryset.filter(availability_status=params.get('status'))
        if last_login:
            try:
                last_login = int(last_login)
                timeago = datetime.utcnow() - timedelta(days=int(last_login))
                queryset = queryset.filter(user__last_login__gte=timeago.date())
            except:
                raise ErrorBadRequest(_("Please provide an integer for lastLogin"))
        role = params.get('role', None)
        for item in similar_to_member_filters:
            if params.get(item, None):
                queryset = queryset.filter(role_details__icontains='"%s": "%s"' % (item, params[item]))
        if role is not None:
            queryset = queryset.filter(member_role__role__slug=role)

        channel = params.get('channel', None)
        if channel:
            if Channel.objects.filter(uid=channel).first():
                member_uids = ChannelMember.objects.filter(channel_id=channel).values_list('member_id', flat=True)
                queryset = queryset.filter(uid__in=member_uids)
            else:
                raise ErrorBadRequest(_("Please provide a valid channel"))

        query = params.get('query', '')
        if query:
            queryset = queryset.fulltext(query)
        sorting_name = params.get('sorting', None)
        if sorting_name == 'name':
            queryset = sorted(queryset, key=lambda a: a.name.lower())
        elif sorting_name == 'name_desc':
            queryset = sorted(queryset, key=lambda a: a.name.lower(), reverse=True)
        elif sorting_name == 'joined':
            queryset = queryset.order_by(*['-joined'])
        elif sorting_name == 'joined_asc':
            queryset = queryset.order_by(*['joined'])
        elif sorting_name == 'points':
            queryset = sorted(queryset, key=lambda m: m.points, reverse=True)
        elif sorting_name == 'month_points':
            queryset = sorted(queryset, key=lambda m: m.month_points, reverse=True)
        elif sorting_name == 'distance':
            if self.user.profile.city:
                point = self.user.profile.city.point
                queryset = queryset.distance(point, field_name='user__profile__city__point').order_by('distance')
            else:
                raise ErrorBadRequest(_("User has no city to sort this filter"))
        elif not sorting_name:
            queryset = queryset.order_by(*['-joined'])
        if not sorting_name:
            queryset = queryset.order_by('user__first_name')

        if params.get('membership_level'):
            queryset = queryset.filter(membership_level__name=params.get('membership_level'))
        if params.get('membership_status'):
            queryset = queryset.filter(
                member_transaction__status=Transaction.MembershipStatus.from_slug(params.get('membership_status')))
        if params.get('renewal_status'):
            queryset = queryset.filter(
                membership_level__renewal_freequency=SubscriptionTemplate.RenewalFreequencies.from_slug(
                    params.get('renewal_status')))
        if params.get('trial_period'):
            queryset = queryset.filter(
                member_transaction__on_trial=Transaction.TrialChoices.from_slug(params.get('trial_period')))

        for key in filterable_roles():
            if key in params:
                search_pattern = '"%s": "%s"' % (key, params[key])
                queryset = queryset.filter(role_details__icontains=search_pattern)
        custom_privacy = params.get('custom_privacy')
        if custom_privacy:
            custom_privacy = ast.literal_eval(custom_privacy)
            queryset = queryset.filter(user__id__in=custom_privacy)

        return queryset

    def load_and_check_ownership(self, network_uid):
        """
        Loads database objects and checks ownership.
        """
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(user=self.user, network=network).values('type').first()
        if (not self.user.id == network.admin_id) and not (member and member['type'] == Member.Types.Admin.value):
            raise ErrorPermissions()
        return network

    def post(self, request, network_uid):
        network = self.load_and_check_ownership(network_uid)
        post_data = self.data
        member_uids = post_data.get('member_id', '')
        action = post_data.get('action')
        member_uids = [uid.strip() for uid in member_uids.split('|')]
        if member_uids:
            if action == 'admin':
                for member in Member.objects.filter(network=network, uid__in=member_uids):
                    member.type = Member.Types.Admin.value
                    member.save()
                    member.delete_from_cache()
            elif action == 'normal':
                for member in Member.objects.filter(network=network, uid__in=member_uids):
                    member.type = Member.Types.Normal.value
                    member.save()
                    member.delete_from_cache()
            return Response({'success': 'Successfully updated members'}, status=status.HTTP_201_CREATED)
        raise ErrorBadRequest({'error': 'Send memberId, multiple values separated by "|"'})

    def check_credentials(self, network):
        if not self.user or not self.user.is_authenticated:
            raise ErrorPermissions()
        elif not Member.objects.filter(Q(network=network,
                                         user=self.user,
                                         state=Member.States.Active.value) &
                                       Q(expires__isnull=True) |
                                       Q(expires__gt=datetime.utcnow())).exists():
            raise ErrorPermissions()
        return True

    def get(self, request, network_uid):
        """Returns a list of Members associated with a Network"""

        network = get_object_or_404(Network.objects.only('uid', 'admin'), uid=network_uid)
        self._network = network
        # if not self.check_credentials(network):
        #     raise ErrorPermissions()
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        queryset = Member.objects.filter(network=network, visibility=True)
        member = Member.objects.filter(network=network, user=self.user).first()

        if (self.user.id == network.admin_id) or \
                (member and member.type == Member.Types.Admin.value):
            admin_member = True
            queryset = queryset.filter(
                state__in=[Member.States.Active.value, Member.States.Pending.value])
        else:
            admin_member = False
            queryset = queryset.filter(state=Member.States.Active.value)

        if member and member.role and member.role.slug == 'external':
            channel_uids = ChannelMember.objects.filter(
                member=member).values_list('channel_id', flat=True)
            member_uids = ChannelMember.objects.filter(
                channel_id__in=channel_uids).values_list('member_id', flat=True)
            queryset = queryset.filter(
                uid__in=member_uids, member_role__role__slug='external')
        else:
            if not admin_member:
                queryset = queryset.exclude(member_role__role__slug='external')

        # queryset = queryset.exclude(user=self.user)
        queryset = queryset.select_related()
        queryset = self.filter_results(queryset, member)
        if self.user.is_authenticated:
            queryset = queryset.annotate_for_user(self.user)
            # point = self.user.profile.point
            # sort by nearme
            # if point:
            #     queryset.distance(point, field_name='user__profile__point').order_by('distance')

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

    serializer_class = MemberSerializer

    def get(self, request, username, member_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        member = Member.objects.filter(uid=member_uid).annotate_for_user(self.user).first()
        if not member:
            raise ErrorBadRequest()
        member.delete_from_cache()
        member.network.delete_from_cache()
        serializer = MemberSerializer(instance=member, network=self.network, user=self.user)
        data = serializer.data
        member_role = {}
        if member.member_role:
            member_role = member.member_role.role.summarized_for_user(self.user, member)
        member_role['info'] = member.role_details

        data['member_role'] = member_role
        data['followingCount'] = Relationship.objects.filter(
            network=member.network,
            status=RelationshipStatus.objects.following(),
            from_user=member.user, follow=True).count()
        data['followerCount'] = Relationship.objects.filter(
            network=member.network,
            status=RelationshipStatus.objects.following(),
            to_user=member.user, follow=True).count()
        if not self.user == member.user and member.member_role:
            data['fields'] = member.member_role.role.summarized_for_user(member.user, member)['fields']
            if 'my_relations' not in data['user']:
                data['user']['my_relations'] = {}

            data['user']['my_relations']['following'] = True if Relationship.objects.filter(
                network=member.network,
                status=RelationshipStatus.objects.following(),
                from_user=self.user, to_user=member.user,
                follow=True).exists() else False
            data['user']['my_relations']['followed'] = True if Relationship.objects.filter(
                network=member.network,
                status=RelationshipStatus.objects.following(),
                from_user=member.user, to_user=self.user,
                follow=True).exists() else False
            data['user']['my_relations']['flagged'] = Flag.objects.filter(
                user=self.user, content_uid=member.uid).first().uid \
                if Flag.objects.filter(user=self.user, content_uid=member.uid).exists() else None
        return Response(data, status=status.HTTP_200_OK)

    def put(self, request, username, member_uid):

        member = get_object_or_404(Member, pk=member_uid)
        member.delete_from_cache()
        old_role = member.role
        current_member_state = member.state
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        if not self.user == member.user:
            raise ErrorPermissions()
        # member_info = self.data.get('memberInfo', None)
        state = self.data.get('state', None)
        member_id = self.data.get('member_id', None)
        code = self.data.get('sms_code', None)

        if code is not None:
            if member.verification_code != code:
                raise ErrorBadRequest(_("Invalid smsCode."))
            elif member.verification_expires < datetime.utcnow():
                raise ErrorBadRequest(_("smsCode expired. Please request for a new code."))

        if member_id:
            if Member.objects.filter(member_id__iexact=member_id).exists():
                raise ErrorBadRequest(_("Member ID already used for another account."))
            else:
                member.member_id = member_id
        if state and state in ['active', '1', 1]:
            member.state = Member.States.Active.value
        elif state and state in ['pending', '0', 0]:
            member.state = Member.States.Pending.value
        member.save()

        # Role update view.
        role = self.data.get('role', None)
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

            if role != old_role and not state:
                if role.validation_method == Role.ValidationMethods.NONE.value:
                    member.state = Member.States.Active.value
                elif role.validation_method in [Role.ValidationMethods.EMAIL.value,
                                                Role.ValidationMethods.EMAIL_DOMAIN.value]:
                    member.state = Member.States.Pending.value
                elif role.validation_method == Role.ValidationMethods.CONFIRM.value:
                    member.state = Member.States.Pending.value
                elif role.validation_method == Role.ValidationMethods.PHONE.value:
                    member.state = Member.States.Pending.value
            # if member.user == member.network.admin:
            #     member.state = Member.States.Active.value

            member = update_role_details(member, role, self.data)
            member.formatted_role = role.summarized_for_user(member.user, member)['formattedRole']

        if self.data.get('availability_status'):
            member.availability_status = self.data.get('availability_status')
            if member.network.status_change_notification:
                inappnotification_type = InAppNotificationType.objects.get(slug='member-status-update')
                member.create_inappnotifications(inappnotification_type, user=member.user)

        if self.data.get('bio_line'):
            member.bio_line = self.data.get('bio_line')
        if self.data.get('visibility'):
            visibility = self.data.get('visibility')
            if visibility in [True, 1, '1', 'True', 'true']:
                member.visibility = True
            else:
                member.visibility = False
        member.save()
        if member.state == Member.States.Active.value and not (current_member_state == Member.States.Active.value):
            post = None
            if member.network.welcome and member.state == Member.States.Active.value:
                post = Post.create_welcome_post(member)
            inappnotification_type = InAppNotificationType.objects.get(slug='new-network-member')
            if not InAppNotifications.objects.filter(
                content_type=ContentType.objects.get_for_model(Member),
                    content_uid=member.uid, inappnotification_type=inappnotification_type).exists():
                member.create_inappnotifications(inappnotification_type, user=member.user, post=post)

        member.user.profile.delete_from_cache()
        update_membership(str(member.uid))
        member.delete_from_cache()
        # member = Member.objects.get(uid=member.uid)
        serializer = MemberSerializer(instance=member, network=self.network, user=self.user)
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
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserMembershipListView(BaseView):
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
        query = params.get('query', '')
        if query:
            queryset = queryset.textsearch(query)
        return queryset

    def get(self, request, username):
        """This resource works with the list of Networks associated with a user"""

        if not self.user.is_authenticated:
            raise ErrorPermissions()

        user = get_object_or_404(User.objects.only('id', 'username'), username=username)
        # print (user, self.user)
        # if not self.user == user:
        #     raise ErrorPermissions()

        queryset = Member.objects.filter(user_id=user.id, network__state=Network.States.Active.value)
        queryset = queryset.select_related('member_role', 'user')
        # queryset = queryset.filter(Q(network__expires__gte=datetime.utcnow()) | Q(network__expires__isnull=True))
        queryset = self.filter_results(queryset)
        # queryset = queryset.weighted_by_state().order_by('weight_state')
        if self.user.is_authenticated:
            queryset = queryset.annotate_for_user(self.user)
        # queryset = queryset.filter(visibility=True)
        network_type = request.GET.get('network_type', None)
        if network_type and network_type in settings.CONFIGURATIONS:
            network_type = settings.CONFIGURATIONS[network_type]['value']
        else:
            network_type = None
        if self.network:
            queryset = queryset.filter(network=self.network)
        if network_type:
            queryset = queryset.filter(network__network_type=network_type)
        queryset = queryset.order_by('-joined')
        return self.paginate(queryset)

    def post(self, request, username):
        # profile_data = None
        role = None
        # work = None
        # education = None
        # content = None
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network_uid = self.data.get('network', None)
        role = self.data.get('role')
        # education = self.data.get('education')
        # work = self.data.get('work')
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
                if member.network.api_request_state == Network.ApiRequestStates.Invite_Only.value:
                    if role.slug == 'external':
                        member.state = Member.States.Active.value
                    else:
                        member.state = Member.States.Pending.value
                member.save()

                # Creating member role
                if role is not None:
                    member_role = MemberRole(role=role, content=member)
                    member_role.save()
                    member.member_role = member_role
                    member.save()
                    member.set_notification_controls

                    # Role validation method goes here
                    if role.validation_method == Role.ValidationMethods.NONE.value:
                        member.state = Member.States.Active.value
                    elif role.validation_method in [Role.ValidationMethods.EMAIL.value,
                                                    Role.ValidationMethods.EMAIL_DOMAIN.value]:
                        member.state = Member.States.Pending.value
                    elif role.validation_method == Role.ValidationMethods.CONFIRM.value:
                        member.state = Member.States.Pending.value
                    elif role.validation_method == Role.ValidationMethods.PHONE.value:
                        member.state = Member.States.Pending.value

                    member.user.profile.delete_from_cache()
                    folder = Folder.objects.get_or_create(
                        name=_('My Favorites'), network=member.network,
                        user=member.user, collaboration=False, visible=False)[0]
                    folder.save()
                    member.folder = folder
                    todolist = Folder.objects.get_or_create(
                        name=_('My Todo List'), network=member.network,
                        repeat_cycle=Folder.RepeatCycles.DAILY.value,
                        user=member.user, collaboration=False, visible=False,
                        issue_collection=True, collection_type=Folder.CollectionTypes.TODOLIST.value)[0]
                    todolist.save()
                    Post.create_todolist_post(todolist)
                    member.todolist = todolist
                    member.save()
                    todo_uids = ['78dddd27-58d6-410e-824d-7add58aa1cf7',
                                 'b92b9ac9-6911-44fd-a72b-cfe7a168b872',
                                 'c3755416-f8b0-4c02-89ae-a1b5cf8aa93c',
                                 'ac0032c6-81ef-495b-87a7-1d2e8608cc89']
                    for todo in ToDo.objects.filter(uid__in=todo_uids):
                        todo.pk = None
                        todo.save()
                        todo.folder = todolist
                        todo.save()
                    member.todolist = todolist
                    member.save()

                    if member.user == network.admin:
                        member.state = Member.States.Active.value

                    # Save related contents here..
                    # result = copy.deepcopy(GROUP_ROLES.get(role.slug, {}))
                    # for item in result:
                    #     if not result[item]['simple']:
                    #         continue
                    #     if self.data.get(result[item]['key']):
                    #         from dateutil import parser
                    #         try:
                    #             converted_val = parser.parse(self.data.get(result[item]['key'])).date()
                    #         except:
                    #             converted_val = self.data.get(result[item]['key'])
                    #         if result[item]['model'] == 'Member':
                    #             contents = [member]
                    #         else:
                    #             content_type = ContentType.objects.get(model=result[item]['model'].lower())
                    #             if result[item]['model'] in ['Work', 'Education']:
                    #                 contents = content_type.get_all_objects_for_this_type(
                    #                     user=self.user, current=True, network=network)
                    #             elif result[item]['model'] == 'Account':
                    #                 contents = content_type.get_all_objects_for_this_type(
                    #                     admin=self.user, network=network)
                    #             else:
                    #                 contents = content_type.get_all_objects_for_this_type(
                    #                     user=self.user, network=network)
                    #         if contents:
                    #             content = contents[0]
                    #         else:
                    #             content = content_type.model_class()()
                    #             content.user = self.user
                    #             content.network = network
                    #             if result[item]['model'] == 'Account':
                    #                 content.admin = self.user

                    #         if result[item]['field'] in FIELD_NAME_MAP:
                    #             field_dict = FIELD_NAME_MAP[result[item]['field']]
                    #             if field_dict['level'] == 1:
                    #                 if content._meta.get_field(
                    #                         field_dict['related_field']).related_model.objects.filter(
                    #                         pk=self.data.get(result[item]['key'])).exists():
                    #                     first_related_obj = content._meta.get_field(
                    #                         field_dict['related_field']).related_model.objects.filter(
                    #                         pk=converted_val)[0]
                    #                 else:
                    #                     if not getattr(content, field_dict['related_field']):
                    #                         if content._meta.get_field(
                    #                                 field_dict['related_field']).related_model.__name__ == 'City':
                    #                             if content._meta.get_field(
                    #                                     field_dict['related_field']).related_model.objects.filter(
                    #                                     uid=self.data.get(result[item]['key'])).exists():
                    #                                 first_related_obj = content._meta.get_field(
                    #                                     field_dict['related_field']).related_model.objects.get(
                    #                                     uid=self.data.get(result[item]['key']))
                    #                             else:
                    #                                 first_related_obj = None
                    #                         else:
                    #                             if not validate_uuid4(converted_val):
                    #                                 first_related_obj = content._meta.get_field(
                    #                                     field_dict['related_field']).related_model()
                    #                                 setattr(first_related_obj, field_dict['field'], converted_val)
                    #                                 first_related_obj.save()
                    #                             else:
                    #                                 first_related_obj = content._meta.get_field(
                    #                                     field_dict['related_field']).related_model.objects.get(
                    #                                     uid=self.data.get(result[item]['key'])).first()
                    #                     else:
                    #                         first_related_obj = getattr(content, field_dict['related_field'])
                    #                 if first_related_obj:
                    #                     if not getattr(first_related_obj, field_dict['field'], None):
                    #                         setattr(first_related_obj, field_dict['field'], converted_val)
                    #                         first_related_obj.save()
                    #                     setattr(content, field_dict['related_field'], first_related_obj)
                    #             elif field_dict['level'] == 2:
                    #                 if not getattr(content, field_dict['related_field']):
                    #                     first_related_obj = content._meta.get_field(
                    #                         field_dict['related_field']).related_model()
                    #                 else:
                    #                     first_related_obj = getattr(content, field_dict['related_field'])

                    #                 if first_related_obj._meta.get_field(field_dict['field']).related_model:
                    #                     if getattr(first_related_obj, field_dict['field'], None):
                    #                         second_related_obj = getattr(first_related_obj, field_dict['field'])
                    #                     else:
                    #                         try:
                    #                             second_related_obj = first_related_obj._meta.get_field(
                    #                                 field_dict['field']).related_model.objects.filter(
                    #                                     name__icontains=converted_val).first()
                    #                         except:
                    #                             if not validate_uuid4(converted_val):
                    #                                 second_related_obj = first_related_obj._meta.get_field(
                    #                                     field_dict['field']).related_model()
                    #                                 setattr(second_related_obj, field_dict['name'], converted_val)
                    #                                 if isinstance(second_related_obj, Address):
                    #                                     if not second_related_obj.source_id:
                    #                                         second_related_obj.source = GeoDataSource.objects.get(
                    #                                             code='system')
                    #                                     if not second_related_obj.city_id:
                    #                                         if member.network.network_type == 3 \
                    #                                                 and not member.network.city:
                    #                                             Member.objects.filter(
                    #                                                 network=member.network, user=member.user).delete()
                    #                                             raise ErrorBadRequest(
                    #                                                 _("Invalid Request, \
                    #                                                     network doesn't have city with it."))
                    #                                         if member.network.city:
                    #                                             second_related_obj.city = member.network.city
                    #                                 second_related_obj.save()
                    #                             else:
                    #                                 second_related_obj = None
                    #                     if not getattr(second_related_obj, field_dict['name'], None):
                    #                         setattr(second_related_obj, field_dict['name'], converted_val)
                    #                         second_related_obj.save()
                    #                     if field_dict['field'] == 'city' and isinstance(second_related_obj, City):
                    #                         first_related_obj.city = second_related_obj
                    #                     else:
                    #                         setattr(first_related_obj, field_dict['field'], second_related_obj)
                    #                 else:
                    #                     if not validate_uuid4(converted_val):
                    #                         setattr(first_related_obj, field_dict['field'], converted_val)
                    #                 if isinstance(first_related_obj, Address):
                    #                     if not first_related_obj.source_id:
                    #                         first_related_obj.source = GeoDataSource.objects.get(code='system')
                    #                 first_related_obj.save()
                    #                 setattr(content, field_dict['related_field'], first_related_obj)

                    #             elif field_dict['level'] == 3:
                    #                 if not getattr(content, field_dict['related_field']):
                    #                     first_related_obj = content._meta.get_field(
                    #                         field_dict['related_field']).related_model()
                    #                     if first_related_obj._meta.get_field(field_dict['field']).related_model:
                    #                         second_related_obj = first_related_obj._meta.get_field(
                    #                             field_dict['field']).related_model()
                    #                         if second_related_obj._meta.get_field(field_dict['name']).related_model:
                    #                             if second_related_obj._meta.get_field(
                    #                                 field_dict['name']).related_model.objects.filter(
                    #                                     uid=converted_val).exists():
                    #                                 obj = second_related_obj._meta.get_field(
                    #                                     field_dict['name']).related_model.objects.get(
                    #                                     uid=converted_val)
                    #                                 setattr(second_related_obj, field_dict['name'], obj)
                    #                             else:
                    #                                 pass
                    #                         if isinstance(second_related_obj, Address):
                    #                             if not second_related_obj.source_id:
                    #                                 second_related_obj.source = \
                    #                                 GeoDataSource.objects.get(code='system')
                    #                         second_related_obj.save()
                    #                         setattr(first_related_obj, field_dict['field'], second_related_obj)
                    #                     else:
                    #                         if not validate_uuid4(converted_val):
                    #                             setattr(first_related_obj, field_dict['related_field'], converted_val)
                    #                     first_related_obj.save()
                    #                     setattr(content, field_dict['related_field'], first_related_obj)
                    #         else:
                    #             if result[item]['field'] in ['start', 'end'] and result[item]['type'] == 'year':
                    #                 date_formated = str(self.data.get(result[item]['key']))
                    #                 value = dparser.parse(date_formated, fuzzy=True, tzinfos=['UTC'])
                    #             elif result[item]['field'] in ['kid_age'] and result[item]['type'] == 'month_year':
                    #                 date_formated = str(self.data.get(result[item]['key']))
                    #                 value = dparser.parse(date_formated, fuzzy=True, tzinfos=['UTC'])
                    #             else:
                    #                 value = self.data.get(result[item]['key'])
                    #                 if result[item]['field'] == 'gender':
                    #                     if value.lower() in ['male', 'm']:
                    #                         value = 'm'
                    #                     else:
                    #                         value = 'f'
                    #             setattr(content, result[item]['field'], value)
                    #         content.save()

                    #         # if not member_role.content:
                    #         member_role.content = content
                    #         member_role.role = role
                    #         member_role.save()
                    #         member.member_role = member_role
                    #         role_details = OrderedDict()
                    #         role_details['role'] = role.slug
                    #         for item in member.member_role.role.summarized_for_user(member.user, member)['fields']:
                    #             value = item['value']
                    #             if isinstance(value, datetime):
                    #                 value = value.year if value else None
                    #             try:
                    #                 value = str(value)
                    #             except:
                    #                 pass
                    #             role_details[item['key']] = value
                    #         member.role_details = role_details
                    network_availability_statuses = member.network.availability_choices.all().first()
                    default_availability = _(getattr(network_availability_statuses, 'name', ''))
                    member.availability_status = self.data.get('availabilityStatus', default_availability)
                    member.save()
                    member = update_role_details(member, role, self.data)
                    member.formatted_role = role.summarized_for_user(member.user, member)['formattedRole']
                    member.save()

                # check inviatation exists for this user
                if Invite.objects.filter(user__isnull=True, method_value=member.user.username,
                                         context_id=member.network_id, context=Invite.ContextTypes.NETWORK.value,
                                         state=Invite.States.ACTIVE.value).exists():
                    Invite.objects.filter(user__isnull=True, method_value=member.user.username,
                                          context_id=member.network_id, context=Invite.ContextTypes.NETWORK.value,
                                          state=Invite.States.ACTIVE.value).update(user=member.user)

                if Invite.objects.filter(
                        user=member.user, context_id=member.network_id,
                        context=Invite.ContextTypes.NETWORK.value, state=Invite.States.ACTIVE.value).exists():

                    invite = Invite.objects.filter(user=member.user, context_id=member.network_id,
                                                   context=Invite.ContextTypes.NETWORK.value,
                                                   state=Invite.States.ACTIVE.value).order_by('created').first()

                    if invite and member.network.reward_trigger.filter(slug='network-invite').exists():
                        reward_trigger = RewardTrigger.objects.get(slug='network-invite')
                        Reward.assign_to_user(user=invite.invited_user, credit_value=reward_trigger.amount,
                                              context=member.network, reward_trigger=reward_trigger)

                    if Member.objects.filter(user=invite.invited_user, network=member.network).exists():
                        member.referred_object = Member.objects.filter(
                            user=invite.invited_user, network=member.network).first()
                        member.save()
                    Invite.objects.filter(user=member.user, context_id=member.network_id,
                                          context=Invite.ContextTypes.NETWORK.value,
                                          state=Invite.States.ACTIVE.value).update(state=Invite.States.ARCHIVED.value)
                if member.network.points_earning:
                    if RewardTrigger.objects.filter(context_uid=str(member.network.uid), trigger='network-join',
                                                    context=RewardTrigger.Contexts.NETWORK.value).exists():
                        reward_trigger = RewardTrigger.objects.filter(
                            context_uid=str(member.network.uid),
                            trigger='network-join',
                            context=RewardTrigger.Contexts.NETWORK.value).first()
                        Reward.assign_to_user(user=member.user, reward_trigger=reward_trigger,
                                              context=RewardTrigger.Contexts.NETWORK.value, member=member,
                                              condition_table=member)
                post = None
                if network.welcome and member.state == Member.States.Active.value:
                    post = Post.create_welcome_post(member)
                if member.state == Member.States.Active.value:
                    inappnotification_type = InAppNotificationType.objects.get(slug='new-network-member')
                    if not InAppNotifications.objects.filter(
                        content_type=ContentType.objects.get_for_model(Member),
                            content_uid=member.uid, inappnotification_type=inappnotification_type).exists():
                        member.create_inappnotifications(inappnotification_type, user=self.user, post=post)
                elif member.state == Member.States.Pending.value:
                    inappnotification_type = InAppNotificationType.objects.get(slug='new-member-request')
                    member.create_inappnotifications(inappnotification_type, user=self.user, post=post)

                member.delete_from_cache()
                member.user.profile.delete_from_cache()
                update_membership.delay(str(member.uid))
                serializer = MemberSerializer(instance=member, network=self.network, user=self.user)
                return Response(serializer.data, status=status.HTTP_201_CREATED)
            else:
                raise ErrorBadRequest(form.errors)
        else:
            member = Member.objects.filter(user=self.user, network=network).first()
            serializer = MemberSerializer(instance=member, network=self.network, user=self.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)


class MembershipReVerification(BaseView):
    """
    Allows user to request verification email link or sms code again

    Post Parameters:
    -- phone
    -- email
    """

    serializer_class = MemberSerializer

    def post(self, request, membership_uid):

        # Load the resource
        member = get_object_or_404(Member, uid=membership_uid)
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        if self.user != member.user:
            raise ErrorPermissions()

        phone = self.data.get('phone', None)
        email = self.data.get('email', None)
        role = member.member_role.role if member.member_role else None
        if role is None:
            raise ErrorBadRequest(_("Member has no proper Role associiated with"))
        else:
            if role.validation_method in [Role.ValidationMethods.EMAIL.value,
                                          Role.ValidationMethods.EMAIL_DOMAIN.value]:
                if email is None:
                    raise ErrorBadRequest(_("Please email in request"))
                else:
                    if email and Member.objects.filter(
                            network=member.network, verification_email=email).exclude(uid=member.uid).exists():
                        raise ErrorBadRequest(
                            _("This email is already associated with another user. Please try another email."))
                    if not validate_email(email):
                        raise ErrorBadRequest(_("Please provide a valid email adddress. (validation failed)"))
                    verification_code = str(randint(100000, 999999))
                    # current_site = Site.objects.get_current()
                    verify_link = \
                        "http://api.peerbie.com/alpha/membership_verification/?code=%s&member_uid=%s&email=%s" %\
                        (verification_code, str(member.uid), email)
                    language = None
                    email_domain = email.split('@')[1]
                    if member.network.api_request_state != Network.ApiRequestStates.Invite_Only.value:
                        if member.network.validation_value and email_domain not in member.network.validation_value:
                            raise ErrorBadRequest(_("Provided email doesn't match with network validation value."))
                    from django.utils import translation
                    from django.utils.safestring import mark_safe
                    if self.user.profile.country:
                        language = self.user.profile.country.default_locale
                        if language:
                            translation.activate(language.code)
                    elif self.user.profile.language:
                            language = member.user.profile.language.code
                            translation.activate(language)
                    if language == 'tr':
                        peerbie_url = 'https://tr.peerbie.com/'
                    else:
                        peerbie_url = '"https://peerbie.com/'
                    context = {
                        'subject': _('Membership, email verification'),
                        'full_name': _("Hi %(fullname)s ") % {'fullname': member.user.profile.get_full_name},
                        'welcome_to': _("Welcome to %(network_name)s") %
                        {'network_name': member.network.formatted_name},
                        'recieved_request': _("We received your request to join the network %(network_name)s ") %
                        {'network_name': member.network.formatted_name},
                        'confirm_text': _("Please confirm your email address by clicking on the button below"),
                        'confirm': _("Click here to confirm"),
                        'thanks': _("- Thanks"),
                        'find_more': _("By the way if you're wondering where you can find more of this"),
                        'visit': mark_safe(_("visit %(peerbie_url)s ") % {'peerbie_url': ''}),
                        'peerbie_url': peerbie_url,
                        'verification_link': verify_link,
                        'footer': _("Sent by Peerbie app %(email)s ") % {'email': 'hello@peerbie.com'},
                    }
                    membership_verification_email.delay(context, email)
                    member.verification_expires = datetime.utcnow() + timedelta(minutes=15)
                    member.verification_code = verification_code
                    member.verification_email = email
                    member.save()
                    member.delete_from_cache()
                    member.user.profile.delete_from_cache()
                    print (verify_link)
                    return Response({'status': 'success', 'verificationCode': '%s' % str(member.verification_code),
                                     'validatePeriod': 15}, status=status.HTTP_200_OK)
            elif role.validation_method == Role.ValidationMethods.PHONE.value:
                if phone is not None:
                    verification_code = str(randint(100000, 999999))
                    message = _('Verification code is  %s for your signup request on PeerBie') % verification_code
                    result = membership_verification_sms(message, phone)
                    member.verification_expires = datetime.utcnow() + timedelta(minutes=15)
                    member.verification_code = verification_code
                    member.save()
                    member.delete_from_cache()
                    member.user.profile.delete_from_cache()
                    return Response({'status': result['status'],
                                     'verificationCode': '%s' % str(member.verification_code),
                                     'validatePeriod': 15, 'message': result['message']}, status=status.HTTP_200_OK)
                else:
                    raise ErrorBadRequest(_("You need to provide a valid phone number."))
        return Response({'status': 'success', 'message': 'validation method not applicable'},
                        status=status.HTTP_400_BAD_REQUEST)


class MembershipVerification(GenericView):
    initial = {'key': 'value'}
    template_name = 'membership_verification.html'

    @method_decorator(csrf_exempt)
    def dispatch(self, request, *args, **kwargs):
        lang = request.GET.get('l') or request.POST.get('l')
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
        code = request.GET.get('code')
        member_uid = request.GET.get('member_uid')
        # email = email[0] if email else None

        from user_agents import parse
        agent = parse(request.META.get('HTTP_USER_AGENT', ''))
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
            from networks.tasks import verify_member
            verify_member.delay(member_uid)
            if agent.is_mobile:
                url = member.network.app_url or 'https://my.peerbie.com/'
            else:
                url = 'https://my.peerbie.com/'
        # request_format = data.get('format')
        result = {'success': success, 'message': message,
                  'url': url, 'verified': verified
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

    serializer_class = MemberSerializer

    def load_and_check_ownership(self, network_uid, member_uid):
        """
        Loads database objects and checks ownership.
        """
        member = Member.objects.filter(uid=member_uid).annotate_for_user(self.user).first()
        if not member:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        if not self.user == member.user and self.user != member.network.admin \
                and not Member.objects.filter(network=member.network, user=self.user, type=Member.Types.Admin.value):
            raise ErrorPermissions()
        return (network, member)

    def get(self, request, network_uid, member_uid):

        network, member = self.load_and_check_ownership(network_uid, member_uid)

        serializer = MemberSerializer(instance=member, network=self.network, user=self.user)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, network_uid, member_uid):

        # if self.access_level == self.AccessLevels.NETWORK:
        network, member = self.load_and_check_ownership(network_uid, member_uid)
        current_member_state = member.state
        state = self.data.get('state', None)
        type = self.data.get('type', 0)
        if type == 'admin':
            member.type = Member.Types.Admin.value
        elif type == 'lead':
            member.type = Member.Types.Lead.value
        elif type == 'normal':
            member.type = Member.Types.Normal.value

        if state == 'inactive':
            # denied_reason = self.data.get('deniedReason', None)
            # member.denied_reason = denied_reason
            member.save()
            welcome_post = PostAttachment.objects.filter(member=member, post__welcome_post=True).first()
            if welcome_post:
                welcome_post.post.delete_from_cache()
                welcome_post.post.delete()
            member.delete_from_cache()
            member.deactivate()
            # if member.user.profile.startup_uid and str(member.network.uid) == str(member.user.profile.startup_uid):
            #     member.user.profile.startup_type = None
            #     member.user.profile.startup_uid = None
            #     member.user.profile.save()
            # network.delete_from_cache()
            # serializer = MemberSerializer(instance=member, network=self.network, user=self.user).data
            return Response({'status': 'Member deactivated'}, status=status.HTTP_200_OK)

        else:
            if state == 'active':
                member.activate()
                post = None
                if network.welcome and member.state == Member.States.Active.value \
                        and not current_member_state == Member.States.Active.value:
                    post = Post.create_welcome_post(member)
                network.delete_from_cache()
                inappnotification_type = InAppNotificationType.objects.get(slug='new-network-member')
                if not InAppNotifications.objects.filter(
                    content_type=ContentType.objects.get_for_model(Member),
                        content_uid=member.uid, inappnotification_type=inappnotification_type).exists():
                    member.create_inappnotifications(
                        inappnotification_type,
                        user=member.user, send_notification_flag=True, post=post)

            # member.delete_from_cache()
            # member.user.profile.delete_from_cache()
            serializer = MemberSerializer(instance=member, network=self.network, user=self.user)
            return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, network_uid, member_uid):
        # status = 'failed'
        network, member = self.load_and_check_ownership(network_uid, member_uid)
        # if self.user == network.admin:
        user = member.user
        inappnotification_type = InAppNotificationType.objects.get(slug='member-termination')
        welcome_post = PostAttachment.objects.filter(member=member, post__welcome_post=True).first()
        if welcome_post:
            welcome_post.post.delete_from_cache()
            welcome_post.post.delete()
        member.create_inappnotifications(inappnotification_type, user=self.user)
        user.profile.delete_from_cache()
        member.delete_from_cache()
        member.deactivate()
        # Member.objects.filter(network=network, user=user).delete()
        if user.profile.startup_uid and str(network.uid) == str(user.profile.startup_uid):
            user.profile.startup_type = None
            user.profile.startup_uid = None
            user.profile.save()
        # status = 'success'
        return Response(status=status.HTTP_204_NO_CONTENT)
