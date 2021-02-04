from datetime import datetime, timedelta, date
import dateutil.parser as dparser

from django.utils.translation import ugettext as _

from django.shortcuts import get_object_or_404
from django.db.models import Q
from django.contrib.contenttypes.models import ContentType

from django.db.models.aggregates import Count
from django.contrib.auth.models import User
from networks.models import Network, Member
from network_settings.models import Location as NetworkLocation
from hashtags.models import HashTag
from generic.models import Reminder


from api.views import BaseView
from api.exceptions import ErrorPermissions, ErrorBadRequest, ErrorCredentials

from rest_framework.response import Response
from rest_framework import status

from ..models import Customer, Attachment
from ..forms import CustomerForm
from ..serializers import CustomerSerializer

from utils.helpers import get_privacy_filtered_results


class CustomerListView(BaseView):
    """
    Lists all the customers.

    type -- Filter customers by type slug.
    query -- Filter customers matching given query.
    sorting -- Sorts the queryset according to the value provided.

    url: alpha/customerlists/<customerlist_uid>/customers/

    form: customers.forms.CustomerForm

    """

    serializer_class = CustomerSerializer

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        params = self.request.GET

        filter_keys = ['type', 'query', 'channel', 'today', 'past', 'open', 'priority',
                       'reminder', 'assigned', 'closedDate', 'completed', 'project', 'product',
                       'assigned_user', 'closed_date', 'status', 'date', 'closed', 'due_date']

        if not Member.objects.filter(network=network, user=self.user).exists():
            raise ErrorCredentials()
        else:
            member = Member.objects.filter(network=network, user=self.user).first()

        contents_from = datetime.now() - timedelta(days=network.show_contents_from_period)
        if member.posts_last_seen:
            contents_from = contents_from if contents_from < member.posts_last_seen else member.posts_last_seen

        limit = params.get('limit')
        offset = params.get('offset')

        if not any(name in params for name in filter_keys):
            filtered_query = True
            self.paginator.filtered_query = True
            queryset = Customer.objects.filter(network=network, modified__gte=contents_from)
        else:
            filtered_query = False
            self.paginator.filtered_query = False
            queryset = Customer.objects.filter(network=network)

        if limit and offset and int(limit) + int(offset) >= queryset.count() and \
                filtered_query or not queryset:
            self.paginator.filtered_query = False
            queryset = Customer.objects.filter(network=network, modified__lte=contents_from)
        queryset = get_privacy_filtered_results(member, queryset, self.user)
        queryset = self.filter_results(queryset)
        queryset = queryset.annotate_for_user(self.user)
        return self.paginate(queryset)

    def filter_results(self, queryset):
        "Apply filter to the queryset"

        params = self.request.GET
        sorting = False
        filter_conditions = []
        if params.get('type', None):
            filter_name = params.get('type', None)
            filter_conditions.append(Q(type=Customer.Types.from_slug(filter_name)))

            # queryset = queryset.filter(type=Customer.Types.from_slug(filter_name))

        # Fulltext filter
        if params.get('query', ''):
            query = params.get('query', '')

            filter_conditions.append(
                Q(title__icontains=query) |
                Q(description__icontains=query) |
                Q(tags__name__icontains=query))

            # queryset = queryset.filter(
            #     Q(title__icontains=query) |
            #     Q(description__icontains=query) |
            #     Q(tags__name__icontains=query))

        channel = params.get('channel', None)
        if channel:
            filter_conditions.append(Q(channel_id=channel))
            # queryset = queryset.filter(channel_id=channel)
        if 'today' in params:
            filter_conditions.append(Q(status=Customer.Status.CLOSED.value, closed_date__date=datetime.now().date()))

            # queryset = queryset.filter(closed_date__date=datetime.now().date(), status=Customer.Status.CLOSED.value)
        if 'past' in params:
            today = date.today()
            weekday = today.weekday()
            start_delta = timedelta(days=weekday, weeks=1)
            start_of_week = today - start_delta
            end_of_week = start_of_week + timedelta(days=5)

            end_of_month = today - timedelta(days=today.day)
            filter_conditions.append(
                Q(status=Customer.Status.OPEN.value) &
                Q(repeat_cycle=Customer.RepeatCycles.DAILY.value, created__date__lt=datetime.now().date()) |
                Q(repeat_cycle=Customer.RepeatCycles.WEEKLY.value, created__date__lt=end_of_week) |
                Q(repeat_cycle=Customer.RepeatCycles.MONTHLY.value, created__date__lt=end_of_month) |
                Q(repeat_cycle=Customer.RepeatCycles.ONE_OFF.value, one_off__date__lt=today))
            # queryset = queryset.filter(status=Customer.Status.OPEN.value).filter(
            #     Q(repeat_cycle=Customer.RepeatCycles.DAILY.value, created__date__lt=datetime.now().date()) |
            #     Q(repeat_cycle=Customer.RepeatCycles.WEEKLY.value, created__date__lt=end_of_week) |
            #     Q(repeat_cycle=Customer.RepeatCycles.MONTHLY.value, created__date__lt=end_of_month) |
            #     Q(repeat_cycle=Customer.RepeatCycles.ONE_OFF.value, one_off__date__lt=today))

        if 'open' in params:
            filter_conditions.append(Q(status=Customer.Status.OPEN.value))

            # queryset = queryset.filter(status=Customer.Status.OPEN.value)
        if 'priority' in params:
            priority = params.get('priority')
            filter_conditions.append(Q(priority=Customer.PriorityType.from_slug(priority)))

            # queryset = queryset.filter(priority=Customer.PriorityType.from_slug(priority))

        if 'assigned' in params:
            filter_conditions.append(Q(assignee=self.user))

            # queryset = queryset.filter(assignee=self.user)
        if 'closedDate' in params:
            closed_date = dparser.parse(params.get('closedDate'), fuzzy=True)
            filter_conditions.append(Q(closed_date__date=closed_date.date()))
            # queryset = queryset.filter(closed_date__date=closed_date.date())
        if 'completed' in params:
            filter_conditions.append(Q(closed_date__isnull=False))

            # queryset = queryset.filter(closed_date__isnull=False)
        if 'project' in params:
            filter_conditions.append(Q(project__slug=params.get('project')))

            # queryset = queryset.filter(project__slug=params.get('project'))
        if 'assigned_user' in params:
            filter_conditions.append(Q(assignee__username=params.get('assigned_user')))

            # queryset = queryset.filter(assignee__username=params.get('assigned_user'))

        if 'status' in params:
            status = params.get('status')
            filter_conditions.append(Q(status=Customer.Status.from_slug(status)))

            # queryset = queryset.filter(status=Customer.Status.from_slug(status))

        if 'date' in params:
            sorting = True
            created_date = dparser.parse(params.get('date'), fuzzy=True)
            filter_conditions.append(
                Q(created__date=created_date.date(), repeat_cycle=Customer.RepeatCycles.DAILY.value) |
                Q(one_off__date=created_date.date(), repeat_cycle=Customer.RepeatCycles.ONE_OFF.value))
            # queryset = queryset.filter(
            #     Q(created__date=created_date.date(), repeat_cycle=Customer.RepeatCycles.DAILY.value) |
            #     Q(one_off__date=created_date.date(),
            #       repeat_cycle=Customer.RepeatCycles.ONE_OFF.value)).order_by('created')

        if 'closed' in params:
            closed = params.get('closed')
            if closed == 'Today':
                filter_conditions.append(Q(closed_date__date=datetime.now().date()))
                # queryset = queryset.filter(closed_date__date=datetime.now().date())
            elif closed == 'Yesterday':
                filter_date = datetime.now() - timedelta(days=1)
                filter_conditions.append(Q(closed_date__date=filter_date.date()))
                # queryset = queryset.filter(closed_date__date=filter_date.date())
            elif closed == 'Last Week':
                today = date.today()
                weekday = today.weekday()
                start_delta = timedelta(days=weekday, weeks=1)
                start_of_week = today - start_delta
                end_of_week = start_of_week + timedelta(days=5)
                filter_conditions.append(
                    Q(closed_date__date__range=[start_of_week, end_of_week]))
                # queryset = queryset.filter(
                #     closed_date__date__range=[start_of_week, end_of_week])
            elif closed == 'Last Month':
                today = date.today()
                end_of_month = today - timedelta(days=today.day)
                start_of_month = end_of_month.replace(day=1)
                filter_conditions.append(
                    Q(closed_date__date__range=[start_of_month, end_of_month]))
                # queryset = queryset.filter(
                #     closed_date__date__range=[start_of_month, end_of_month])
            elif closed == 'All Time':
                filter_conditions.append(Q(status=Customer.Status.CLOSED.value))
                # queryset = queryset.filter(status=Customer.Status.CLOSED.value)
        queryset = queryset.filter(reduce(lambda a, b: a & b, filter_conditions)) if filter_conditions else queryset

        if 'reminder' in params:
            uids = Reminder.objects.filter(
                user=self.user, content_uid__in=queryset.values_list('uid', flat=True),
                content_type=ContentType.objects.get_for_model(Customer)).values_list('content_uid', flat=True)
            queryset = Customer.objects.filter(uid__in=uids).annotate_for_user(self.user)

        due_date = params.get('due_date', None)
        sort_priority = params.get('sort_priority', None)
        sort_name = params.get('sort_title', None)

        if due_date:
            sorting = True
            queryset = queryset.order_by('repeat_cycle')

        if sort_priority:
            sorting = True
            queryset = queryset.order_by('priority', 'repeat_cycle')

        if 'assignee' in params:
            sorting = True
            queryset = queryset.order_by('assignee__first_name', 'priority')

        if sort_name:
            sorting = True
            queryset = queryset.order_by('title')
        if not sorting:
            queryset = queryset.distinct().order_by('repeat_cycle')
        return queryset

    def post(self, request, network_uid):

        network = get_object_or_404(Network, pk=network_uid)
        if self.user.is_authenticated:
            data = self.data.copy()
            images = data.getlist('images', [])
            if len(images) == 1 and '|' in images[0]:
                images = images[0].split('|')
                data.pop("images")
                data.setlist('images', images)

            custom_privacy = data.get('custom_privacy', None)
            if data.get('network') and not Network.objects.filter(uid=data.get('network')).first():
                raise ErrorBadRequest('Invalid Network')

            form = CustomerForm(data)

            if 'location' in data and not NetworkLocation.objects.filter(uid=data.get('location')).exists():
                raise ErrorBadRequest(_("'%s' is not a valid location") % data.get('location'))
            if 'member' in data and not Member.objects.filter(uid=data.get('member')).exists():
                raise ErrorBadRequest(_("'%s' is not a valid member uid") % data.get('member'))
            if form.is_valid():
                customer = form.save()
                customer.user = self.user
                customer.open_date = datetime.now()
                customer.type = Customer.Types.CUSTOMER.value
                customer.network = network
                if not data.get('status', None):
                    customer.status = Customer.Status.OPEN.value
                customer.save()
                image_saved = False
                attachment_type = data.get('attachment_type', None)
                if data.get('images', None):
                    image_saved = True
                    form.save_m2m(customer)

                if attachment_type:
                    if Attachment.AttachmentTypes.from_slug(attachment_type) == \
                            Attachment.AttachmentTypes.PHOTO.value:
                        if not image_saved:
                            form.save_m2m(customer)
                    elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                            Attachment.AttachmentTypes.URL.value:
                        form.save_url(customer)
                    elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                            Attachment.AttachmentTypes.LOCATION.value:
                        form.save_location(customer)
                    elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                            Attachment.AttachmentTypes.MEMBER.value:
                        form.save_member(customer)
                    else:
                        form.save_attachment(customer, attachment_type)

                if custom_privacy:
                    customer.custom_privacy = custom_privacy

                if self.data.get('content_privacy', None):
                    customer.content_privacy = self.data.get('content_privacy')
                if 'hashtags' in data:
                    for hashtag in data['hashtags'].split(','):
                        hashtag = HashTag.objects.get_or_create(name=hashtag.strip(), network=customer.network)[0]
                        if hashtag not in customer.tags.all():
                            customer.tags.add(hashtag)

                if 'mentioned_users' in data:
                    for mentioned_user in data.get('mentioned_users').split(','):
                        mentioned_user = mentioned_user.strip()
                        if User.objects.filter(username=mentioned_user).exists():
                            user = User.objects.get(username=mentioned_user)
                            if user not in customer.mentioned_users.all():
                                customer.mentioned_users.add(user)
                serializer = CustomerSerializer(instance=customer, network=self.network, user=self.user)
                return Response(serializer.data, status=status.HTTP_201_CREATED)
            else:
                raise ErrorBadRequest(form.errors)
        else:
            raise ErrorPermissions()


class CustomerDetailView(CustomerListView):
    """
    Provides the detail of customer.

    url: alpha/customers/<customer_uid>/

    form: customers.forms.CustomerChangeForm

    """

    serializer_class = CustomerSerializer

    def get(self, request, customer_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        else:
            queryset = Customer.objects.filter(uid=customer_uid)
            queryset = queryset.annotate_for_user(self.user)
            customer = queryset.first()
            serializer = CustomerSerializer(instance=customer)
            return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, customer_uid):
        customer = get_object_or_404(Customer, pk=customer_uid)
        data = self.data

        content_privacy = data.get('content_privacy', None)
        custom_privacy = data.get('custom_privacy', None)
        images = data.getlist('images', [])
        channel = data.get('channel', None)
        data['channel'] = channel

        if len(images) == 1 and '|' in images[0]:
            images = images[0].split('|')
            data.pop("images")
            data.setlist('images', images)

        form = CustomerForm(data, instance=customer)
        if form.is_valid():
            customer = form.save()
            customer.content_privacy = content_privacy
            customer.custom_privacy = custom_privacy
            if not channel:
                customer.channel = None
            if data.get('closed_date'):
                closed_date = dparser.parse(data.get('closed_date'), fuzzy=True)
                customer.closed_date = closed_date
            customer.save()
            customer.tags.remove()
            if 'hashtags' in data:
                for hashtag in data['hashtags'].split(','):
                    hashtag = HashTag.objects.get_or_create(name=hashtag.strip(), network=customer.network)[0]
                    if hashtag not in customer.tags.all():
                        customer.tags.add(hashtag)
            if 'mentioned_users' in data:
                for mentioned_user in data.get('mentioned_users').split(','):
                    mentioned_user = mentioned_user.strip()
                    if User.objects.filter(username=mentioned_user).exists():
                        user = User.objects.get(username=mentioned_user)
                        if user not in customer.mentioned_users.all():
                            customer.mentioned_users.add(user)
            if 'number_of_opens' in data:
                customer.number_of_opens = data.get('number_of_opens')
            customer.save()

            image_saved = False
            if self.data.get('images', None):
                image_saved = True
                form.save_m2m(customer)

            attachment_type = self.data.get('attachment_type', None)
            if attachment_type:
                if Attachment.AttachmentTypes.from_slug(attachment_type) == Attachment.AttachmentTypes.PHOTO.value:
                    if not image_saved:
                        form.save_m2m(customer)
                elif Attachment.AttachmentTypes.from_slug(attachment_type) == Attachment.AttachmentTypes.URL.value:
                    form.save_url(customer)
                elif Attachment.AttachmentTypes.from_slug(attachment_type) ==\
                        Attachment.AttachmentTypes.LOCATION.value:
                    form.save_location(customer)
                elif Attachment.AttachmentTypes.from_slug(attachment_type) == Attachment.AttachmentTypes.MEMBER.value:
                    form.save_member(customer)
                else:
                    form.save_attachment(customer, attachment_type)
            if not image_saved and not attachment_type:
                Attachment.objects.filter(issue=customer).delete()

            customer.delete_from_cache()
            serializer = CustomerSerializer(instance=customer)
            return Response(serializer.data, status=status.HTTP_200_OK)
        else:
            raise ErrorBadRequest(form.errors)

    def check_access(self, customer):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        member = None
        if customer.network:
            member = Member.objects.filter(user=self.user, network=customer.network).first()

        if self.user == customer.user or (customer.network and self.user == customer.network.admin) or\
                (member and member.type == Member.Types.Admin.value):
            return
        raise ErrorPermissions()

    def delete(self, request, customer_uid):
        customer = get_object_or_404(Customer, pk=customer_uid)

        self.check_access(customer)

        customer.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CustomerStautsListView(CustomerListView):

    serializer_class = CustomerSerializer

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        if not Member.objects.filter(network=network, user=self.user).exists():
            raise ErrorCredentials()
        else:
            member = Member.objects.filter(network=network, user=self.user).first()

        queryset = Customer.objects.filter(network=network)
        queryset = get_privacy_filtered_results(member, queryset, self.user)
        queryset = queryset.values('status').order_by('status').annotate(todos=Count('uid'))
        resp = []
        for i in queryset:
            resp.append({
                'customerCount': i['todos'], 'status': Customer.Status(i['status']).name,
                'slug': Customer.Status.to_slug(i['status'])})
        return Response(resp, status=status.HTTP_200_OK)
