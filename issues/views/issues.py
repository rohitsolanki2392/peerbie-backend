import logging
# import ast
# import operator
import math
from datetime import datetime, timedelta, date
from decimal import Decimal

from dateutil.relativedelta import relativedelta
from dateutil.rrule import DAILY, rrule, MO, TU, WE, TH, FR
import dateutil.parser as dparser

from django.utils.translation import ugettext as _
from django.template.defaultfilters import slugify
from django.db.models import Q

from django.shortcuts import get_object_or_404
from django.contrib.auth.models import User
from django.contrib.gis.geos import Point

from django.contrib.contenttypes.models import ContentType

from rest_framework.response import Response
from rest_framework import status

from api.exceptions import ErrorPermissions, ErrorBadRequest, ErrorCredentials
from api.views import BaseView

from ..models import Issue, Attachment, Product, Project, Customer
from ..forms import IssueForm
from ..serializers import IssueSerializer, ProductSerializer, ProjectSerializer

# from users.models import ContactInformation, Tag
from notifications.models import InAppNotificationType
from networks.models import Network, Member, Channel, ChannelMember
from network_settings.models import Location as NetworkLocation
from folders.models import Folder, FolderContents
from generic.models import Reminder
# from users.models import Profile
# from users.tasks import update_last_seen
from hashtags.models import HashTag
# from questions.models import Choice
from utils.views.branchio import generate_branch_io_share_url
from utils.helpers import get_privacy_filtered_results, validate_assign_reward, remove_reward

loger = logging.getLogger('commands')


class ContentError(Exception):
    pass


class IssueViewBase(BaseView):

    serializer_class = IssueSerializer

    def parse_point(self, string):
        """Parse a latitude,longitude pair"""
        try:
            latitude, longitude = string.split(',')
            latitude, longitude = (float(latitude), float(longitude))
            return Point(longitude, latitude, srid=4326)
        except:
            raise ErrorBadRequest('Invalid near parameter')


class IssueListView(IssueViewBase):
    """
    Lists all the issues.

    type -- Filter issues by type slug.
    query -- Filter issues matching given query.
    sorting -- Sorts the queryset according to the value provided.

    url: alpha/issues/

    form: issues.forms.IssueForm

    """

    def get(self, request):

        queryset = Issue.objects.all()
        if self.network:
            queryset = queryset.filter(network=self.network)

        queryset = self.filter_results(queryset)
        if self.user.is_authenticated:
            queryset = queryset.annotate_for_user(self.user)
        return self.paginate(queryset)

    def filter_results(self, queryset):
        """Apply filter to the queryset"""

        sort_order = []
        params = self.request.GET
        filter_name = params.get('type', None)
        if filter_name:
            queryset = queryset.filter(type=Issue.Types.from_slug(filter_name))

        # Fulltext filter
        query = params.get('query', '')
        if query:
            queryset = queryset.fulltext(query)

        sort_order.append('-created')
        queryset = queryset.order_by(*sort_order)

        channel = params.get('channel', None)
        if channel:
            queryset = queryset.filter(channel_id=channel)
        queryset = queryset.distinct()
        return queryset

    def post(self, request):

        if self.user.is_authenticated:
            data = self.data.copy()
            images = data.getlist('images', [])
            if len(images) == 1 and '|' in images[0]:
                images = images[0].split('|')
                data.pop("images")
                data.setlist('images', images)
            title = data.get('title')
            custom_privacy = data.get('custom_privacy', None)
            if data.get('network') and not Network.objects.filter(uid=data.get('network')).first():
                raise ErrorBadRequest('Invalid Network')

            if data.get('network'):
                network = Network.objects.filter(uid=data.get('network')).first()
                self.network = network
            customer = data.get('customer', None)
            if customer:
                if not Customer.objects.filter(uid=customer).exists():
                    raise ErrorBadRequest('Invalid customer uid sent')
                else:
                    customer = Customer.objects.filter(uid=customer).first()
            try:
                products = self.data.getlist('products')
            except:
                products = self.data['products']
            if isinstance(products, str):
                products = products.split(',')
            if len(products) == 1:
                products = products[0].split(',')

            # remove duplication without altering order
            products = [x.strip() for i, x in enumerate(products) if x not in products[i + 1:]]
            # If there's nothing to do, ignore
            valid_products = []
            for item in products:
                item = item.strip()
                if not Product.objects.filter(network=network, slug=item).exists():
                    raise ErrorBadRequest('Invalid product %s in products' % item)
                else:
                    valid_products.append(Product.objects.filter(network=network, slug=item).first())

            if not valid_products:
                raise ErrorBadRequest('Invalid products')
            form = IssueForm(data)
            attachment_type = data.get('attachment_type', None)

            if 'location' in data and not NetworkLocation.objects.filter(uid=data.get('location')).exists():
                raise ErrorBadRequest(_("'%s' is not a valid location") % data.get('location'))
            if 'member' in data and not Member.objects.filter(uid=data.get('member')).exists():
                raise ErrorBadRequest(_("'%s' is not a valid member uid") % data.get('member'))
            if attachment_type:
                if Attachment.AttachmentTypes.from_slug(attachment_type) == \
                        Attachment.AttachmentTypes.URL.value and not data.get('url'):
                    raise ErrorBadRequest('url should be specified')
                elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                        Attachment.AttachmentTypes.LOCATION.value and not data.get('location'):
                    raise ErrorBadRequest('location should be specified')
                elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                        Attachment.AttachmentTypes.MEMBER.value and not data.get('member'):
                    raise ErrorBadRequest('member should be specified')
            if form.is_valid():
                issue = form.save()
                issue.user = self.user
                issue.open_date = datetime.now()
                issue.number_of_opens = 1
                issue.network = network

                if not data.get('status', None):
                    issue.status = Issue.Status.OPEN.value
                if customer:
                    issue.customer = customer
                issue.save()
                image_saved = False
                if data.get('images', None):
                    image_saved = True
                    form.save_m2m(issue)

                if attachment_type:
                    if Attachment.AttachmentTypes.from_slug(attachment_type) == \
                            Attachment.AttachmentTypes.PHOTO.value:
                        if not image_saved:
                            form.save_m2m(issue)
                    elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                            Attachment.AttachmentTypes.URL.value:
                        form.save_url(issue)
                    elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                            Attachment.AttachmentTypes.LOCATION.value:
                        form.save_location(issue)
                    elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                            Attachment.AttachmentTypes.MEMBER.value:
                        form.save_member(issue)
                    else:
                        form.save_attachment(issue, attachment_type)

                if custom_privacy:
                    issue.custom_privacy = custom_privacy

                if self.data.get('content_privacy', None):
                    issue.content_privacy = self.data.get('content_privacy')
                if 'hashtags' in data:
                    for hashtag in data['hashtags'].split(','):
                        hashtag = HashTag.objects.get_or_create(name=hashtag.strip(), network=issue.network)[0]
                        if hashtag not in issue.tags.all():
                            issue.tags.add(hashtag)

                if 'mentioned_users' in data:
                    for mentioned_user in data.get('mentioned_users').split(','):
                        mentioned_user = mentioned_user.strip()
                        if User.objects.filter(username=mentioned_user).exists():
                            user = User.objects.get(username=mentioned_user)
                            if user not in issue.mentioned_users.all():
                                issue.mentioned_users.add(user)
                issue.save()
                multiple_issues = [issue]

                first_product = valid_products.pop()
                issue.product = first_product
                issue.title = '[%s] - %s' % (issue.product.slug, title)
                issue.share_url = generate_branch_io_share_url(issue)
                issue.save()
                assign_folder = True if not data.get('channel', None) or not data.get('channel', None) else False
                folder = Folder.fetch_and_assign_issue(issue, assign_folder=assign_folder)
                for product in valid_products:
                    new_issue = issue
                    new_issue.pk = None
                    # new_issue.save()
                    new_issue.product = product
                    new_issue.title = '[%s] - %s' % (new_issue.product.slug, title)
                    new_issue.save()
                    new_issue.share_url = generate_branch_io_share_url(issue)
                    new_issue.save()
                    attachment_type = data.get('attachment_type', None)
                    if data.get('images', None):
                        image_saved = True
                        form.save_m2m(new_issue)

                    if attachment_type:
                        if Attachment.AttachmentTypes.from_slug(attachment_type) == \
                                Attachment.AttachmentTypes.PHOTO.value:
                            if not image_saved:
                                form.save_m2m(new_issue)
                        elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                                Attachment.AttachmentTypes.URL.value:
                            form.save_url(new_issue)
                        elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                                Attachment.AttachmentTypes.LOCATION.value:
                            form.save_location(new_issue)
                        elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                                Attachment.AttachmentTypes.MEMBER.value:
                            form.save_member(new_issue)
                        else:
                            form.save_attachment(issue, attachment_type)
                    Folder.fetch_and_assign_issue(new_issue, assign_folder=assign_folder)
                    multiple_issues.append(new_issue)

                issue.save()
                member_id = self.member.uid if self.member else None
                validate_assign_reward.delay(instance_id=issue.uid, instance_type='Issue', slug='add-issue',
                                             member_id=member_id, user_id=self.user.id,
                                             network_id=issue.network_id)
                inappnotification_type = InAppNotificationType.objects.get(slug='issue')
                for p in multiple_issues:
                    if folder.visible:
                        p.create_inappnotifications(self.user, inappnotification_type)
                serializer = IssueSerializer(instance=issue)
                return Response(serializer.data, status=status.HTTP_200_OK)
            else:
                raise ErrorBadRequest(form.errors)
        else:
            raise ErrorPermissions()


class IssueDetailView(IssueViewBase):
    """
    Provides the detail of issue.

    url: alpha/issues/<issue_uid>/

    form: issues.forms.IssueChangeForm

    """

    serializer_class = IssueSerializer

    def get(self, request, issue_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        else:
            queryset = Issue.objects.filter(uid=issue_uid).annotate_for_user(self.user)
            issue = queryset.first()
            if issue.user != self.user and issue.network and Member.objects.filter(
                    network=issue.network, user=self.user).exists():
                member = Member.objects.filter(network=issue.network, user=self.user).first()
                queryset = get_privacy_filtered_results(member, queryset, self.user)
            issue = queryset.first()
            if not issue:
                raise ErrorPermissions()
            serializer = IssueSerializer(instance=issue)
            return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, issue_uid):
        issue = get_object_or_404(Issue, pk=issue_uid)
        old_status = issue.status
        data = self.data
        # self.check_resource_ownership(issue)
        if 'products' in data:
            data.pop('products')

        project = data.get('project')

        content_privacy = data.get('content_privacy', None)
        custom_privacy = data.get('custom_privacy', None)
        images = data.getlist('images', [])
        channel = data.get('channel', None)
        data['channel'] = channel
        if len(images) == 1 and '|' in images[0]:
            images = images[0].split('|')
            data.pop("images")
            data.setlist('images', images)
        customer = data.get('customer', None)
        if customer:
            if not Customer.objects.filter(uid=customer).exists():
                raise ErrorBadRequest('Invalid customer uid sent')
            else:
                customer = Customer.objects.filter(uid=customer).first()
        attachment_type = self.data.get('attachment_type', None)
        if 'location' in data and not NetworkLocation.objects.filter(uid=data.get('location')).exists():
                raise ErrorBadRequest(_("'%s' is not a valid location") % data.get('location'))
        if 'member' in data and not Member.objects.filter(uid=data.get('member')).exists():
            raise ErrorBadRequest(_("'%s' is not a valid member uid") % data.get('member'))
        if attachment_type:
            if Attachment.AttachmentTypes.from_slug(attachment_type) == \
                    Attachment.AttachmentTypes.URL.value and not data.get('url'):
                raise ErrorBadRequest('url should be specified')
            elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                    Attachment.AttachmentTypes.LOCATION.value and not data.get('location'):
                raise ErrorBadRequest('location should be specified')
            elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                    Attachment.AttachmentTypes.MEMBER.value and not data.get('member'):
                raise ErrorBadRequest('member should be specified')

        form = IssueForm(data, instance=issue)
        if form.is_valid():
            issue = form.save()
            # tag = data.get('tag', None)
            issue.content_privacy = content_privacy
            issue.custom_privacy = custom_privacy
            if not channel:
                issue.channel = None
            if customer:
                issue.customer = customer
            issue.save()

            issue.tags.remove()
            if 'hashtags' in data:
                for hashtag in data['hashtags'].split(','):
                    hashtag = HashTag.objects.get_or_create(name=hashtag.strip(), network=issue.network)[0]
                    if hashtag not in issue.tags.all():
                        issue.tags.add(hashtag)
            if 'mentioned_users' in data:
                for mentioned_user in data.get('mentioned_users').split(','):
                    mentioned_user = mentioned_user.strip()
                    if User.objects.filter(username=mentioned_user).exists():
                        user = User.objects.get(username=mentioned_user)
                        if user not in issue.mentioned_users.all():
                            issue.mentioned_users.add(user)
            if not project:
                issue.project = None

            issue.save()
            if old_status != issue.status:
                if issue.status == Issue.Status.IN_PROGRESS.value:
                    issue.assignee = self.user
                    issue.in_progress_date = datetime.now()
                if issue.status == Issue.Status.OPEN.value:
                    issue.open_date = datetime.now()
                    remove_reward.delay(issue.uid, 'issue')
                    issue.number_of_opens += 1

                if issue.status == Issue.Status.CLOSED.value:
                    issue.closed_date = datetime.now()
                    diff = issue.closed_date - issue.open_date
                    issue.elapsed_time += diff.days

                if issue.status == Issue.Status.FIXED.value:
                    issue.fix_date = datetime.now()
                    diff = relativedelta(issue.fix_date, issue.in_progress_date)
                    hours, minutes = diff.hours, diff.minutes
                    working_days = len(list(rrule(
                        DAILY, dtstart=issue.in_progress_date, until=issue.fix_date,
                        byweekday=(MO, TU, WE, TH, FR))))
                    if working_days:
                        working_days -= 1
                    total_hours = working_days * 8
                    if hours > 8:
                        total_hours += 8
                    else:
                        total_hours += hours
                    minutes = "0%s" % minutes if minutes <= 9 else minutes
                    development_time = Decimal(issue.development_time) + Decimal("%s.%s" % (total_hours, minutes))
                    frac, whole = math.modf(development_time)
                    if frac > 0.60:
                        issue.development_time = round(whole + 1 + frac - 0.60, 2)
                    else:
                        issue.development_time = development_time
            issue.save()
            image_saved = False
            if self.data.get('images', None):
                image_saved = True
                form.save_m2m(issue)

            attachment_type = self.data.get('attachment_type', None)
            if attachment_type:
                if Attachment.AttachmentTypes.from_slug(attachment_type) == Attachment.AttachmentTypes.PHOTO.value:
                    if not image_saved:
                        form.save_m2m(issue)
                elif Attachment.AttachmentTypes.from_slug(attachment_type) == Attachment.AttachmentTypes.URL.value:
                    form.save_url(issue)
                elif Attachment.AttachmentTypes.from_slug(attachment_type) ==\
                        Attachment.AttachmentTypes.LOCATION.value:
                    form.save_location(issue)
                elif Attachment.AttachmentTypes.from_slug(attachment_type) == Attachment.AttachmentTypes.MEMBER.value:
                    form.save_member(issue)
                else:
                    form.save_attachment(issue, attachment_type)
            if not image_saved and not attachment_type:
                Attachment.objects.filter(issue=issue).delete()

            assign_folder = True if not self.data.get('channel', None) \
                or not self.data.get('channel', None) else False
            folder = Folder.fetch_and_assign_issue(issue, assign_folder=assign_folder)
            folder.open_count = folder.issues.filter(status=Issue.Status.OPEN.value).count()
            folder.save()
            inappnotification_type = InAppNotificationType.objects.get(slug='issue')

            issue.create_inappnotifications(self.user, inappnotification_type)

            issue.delete_from_cache()
            serializer = IssueSerializer(instance=issue)
            return Response(serializer.data, status=status.HTTP_200_OK)
        else:
            raise ErrorBadRequest(form.errors)

    def check_access(self, issue):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        member = None
        if issue.network:
            member = Member.objects.filter(user=self.user, network=issue.network).first()

        if self.user == issue.user or (issue.network and self.user == issue.network.admin) or\
                (member and member.type == Member.Types.Admin.value):
            return
        raise ErrorPermissions()

    def delete(self, request, issue_uid):
        issue = get_object_or_404(Issue, pk=issue_uid)

        self.check_access(issue)

        issue.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProductsListView(IssueViewBase):
    """
    Lists all the products of a network.

    url: alpha/network/<network_uid>/products/

    """

    serializer_class = ProductSerializer

    def get(self, request, network_uid):

        network = get_object_or_404(Network, pk=network_uid)

        archived = request.GET.get('archived', False)
        if archived:
            products = Product.archived_objects
        else:
            products = Product.objects

        queryset = products.filter(network=network)
        author_queryset = queryset.filter(user=self.user)

        if Member.objects.filter(network=network, user=self.user).exists():
            member = Member.objects.filter(network=network, user=self.user).first()
        else:
            raise ErrorPermissions()
        queryset = get_privacy_filtered_results(member, queryset, self.user)

        queryset = queryset | author_queryset
        queryset = queryset.distinct()
        return self.paginate(queryset)

    def post(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)

        if self.user.is_authenticated:
            data = self.data.copy()
            channel = None
            name = data.get('product')
            archived = data.get('archived', False)

            slug = slugify(name)
            if data.get('channel'):
                if not Channel.objects.filter(uid=data.get('channel')).exists():
                    raise ErrorBadRequest("Invalid Channel")
                else:
                    channel = Channel.objects.filter(uid=data.get('channel')).first()
            if not Product.objects.filter(slug=slug).exists():
                product = Product(name=name, slug=slug)
                product.save()
            else:
                product = Product.objects.filter(slug=slug).first()

            if data.get('custom_privacy'):
                product.custom_privacy = data.get('custom_privacy')

            if data.get('content_privacy', None):
                product.content_privacy = data.get('content_privacy')
            if archived in ['True', 'true', True, 1, '1']:
                product.archived = True
            else:
                product.archived = False
            product.channel = channel
            product.user = self.user
            product.network = network
            product.save()
            serializer = ProductSerializer(instance=product)
            return Response(serializer.data, status=status.HTTP_200_OK)


class ProductDetailView(BaseView):
    """
    Provides the detail of product.

    url: alpha/network/<network_uid>/products/<product_uid>/

    """

    serializer_class = ProductSerializer

    def get(self, request, network_uid, product_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        else:
            network = get_object_or_404(Network, pk=network_uid)

            archived = request.GET.get('archived', False)
            if archived:
                products = Product.archived_objects
            else:
                products = Product.objects

            product = get_object_or_404(products, pk=product_uid)

            if product.network != network:
                raise ErrorBadRequest()
            queryset = products.filter(uid=product_uid)
            if network and Member.objects.filter(network=network, user=self.user).exists():
                member = Member.objects.filter(network=network, user=self.user).first()
                queryset = get_privacy_filtered_results(member, queryset, self.user)
            product = queryset.first()
            if not product:
                raise ErrorPermissions()
            serializer = ProductSerializer(instance=product)
            return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, network_uid, product_uid):
        name = None
        channel = None
        network = get_object_or_404(Network, pk=network_uid)

        archived = request.GET.get('archived', False)
        if archived:
            products = Product.archived_objects
        else:
            products = Product.objects

        product = get_object_or_404(products, pk=product_uid)

        if product.network != network:
            raise ErrorBadRequest()
        data = self.data.copy()
        name = data.get('product')
        content_privacy = data.get('content_privacy', None)
        custom_privacy = data.get('custom_privacy', None)
        archived = data.get('archived', False)
        if data.get('channel'):
            if not Channel.objects.filter(uid=data.get('channel')).exists():
                raise ErrorBadRequest("Invalid Channel")
            else:
                channel = Channel.objects.filter(uid=data.get('channel')).first()
        if name:
            slug = slugify(name)

        product.custom_privacy = custom_privacy
        product.content_privacy = content_privacy
        if name:
            product.name = name
            product.slug = slug
        if archived in ['True', 'true', True, 1, '1']:
            product.archived = True
        else:
            product.archived = False
        product.channel = channel
        product.user = self.user
        product.network = network
        product.save()
        serializer = ProductSerializer(instance=product)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, network_uid, product_uid):
        network = get_object_or_404(Network, pk=network_uid)
        product = get_object_or_404(Product, pk=product_uid)
        if product.network != network:
            raise ErrorBadRequest()
        folders = Folder.objects.filter(slug__startswith=product.slug, network=network)
        FolderContents.objects.filter(folder_id__in=folders.values_list('uid', flat=True)).delete()
        Issue.objects.filter(product=product, network=network).delete()
        folders.delete()

        product.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ArchivedProjectsListView(IssueViewBase):
    """
    Lists all the projects of a network.

    url: alpha/network/<network_uid>/archived_projects/

    """

    serializer_class = ProjectSerializer

    def get(self, request, network_uid):

        network = get_object_or_404(Network, pk=network_uid)
        queryset = Project.archived_objects.filter(network=network)
        author_queryset = queryset.filter(user=self.user)
        if Member.objects.filter(network=network, user=self.user).exists():
            member = Member.objects.filter(network=network, user=self.user).first()
        else:
            raise ErrorPermissions()

        queryset = get_privacy_filtered_results(member, queryset, self.user)
        queryset = queryset | author_queryset
        # queryset = queryset.annotate_for_user(self.user)
        queryset = queryset.distinct()

        return self.paginate(queryset)


class ProjectsListView(IssueViewBase):
    """
    Lists all the projects of a network.

    url: alpha/network/<network_uid>/projects/

    """

    serializer_class = ProjectSerializer

    def get(self, request, network_uid):

        network = get_object_or_404(Network, pk=network_uid)
        archived = request.GET.get('archived', False)
        if archived:
            projects = Project.archived_objects
        else:
            projects = Project.objects
        queryset = projects.filter(network=network)
        author_queryset = queryset.filter(user=self.user)
        if Member.objects.filter(network=network, user=self.user).exists():
            member = Member.objects.filter(network=network, user=self.user).first()
        else:
            raise ErrorPermissions()

        queryset = get_privacy_filtered_results(member, queryset, self.user)
        queryset = queryset | author_queryset
        # queryset = queryset.annotate_for_user(self.user)
        queryset = queryset.distinct()

        return self.paginate(queryset)

    def post(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)

        if self.user.is_authenticated:
            channel = None
            data = self.data.copy()
            name = data.get('name')
            slug = slugify(name)
            archived = data.get('archived', False)

            if not Project.objects.filter(slug=slug).exists():
                project = Project(name=name, slug=slug)
                project.save()
            else:
                project = Project.objects.filter(slug=slug).first()
            if data.get('channel'):
                if not Channel.objects.filter(uid=data.get('channel')).exists():
                    raise ErrorBadRequest("Invalid Channel")
                else:
                    channel = Channel.objects.filter(uid=data.get('channel')).first()
            project.start_date = data.get('start_date', None)
            project.end_date = data.get('end_date', None)
            project.network = network
            project.channel = channel
            project.user = self.user

            if data.get('custom_privacy'):
                project.custom_privacy = data.get('custom_privacy')

            if data.get('content_privacy', None):
                project.content_privacy = data.get('content_privacy')
            if archived in ['True', 'true', True, 1, '1']:
                project.archived = True
            else:
                project.archived = False
            project.save()
            if project.archived:
                project = Project.archived_objects.filter(uid=project.uid).annotate_for_user(self.user).first()
            else:
                project = Project.objects.filter(uid=project.uid).annotate_for_user(self.user).first()
            serializer = ProjectSerializer(instance=project, user=self.user)
            return Response(serializer.data, status=status.HTTP_200_OK)


class ProjectDetailView(BaseView):
    """
    Provides the detail of project.

    url: alpha/network/<network_uid>/projects/<project_uid>/

    """

    serializer_class = ProjectSerializer

    def get(self, request, network_uid, project_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        else:
            network = get_object_or_404(Network, pk=network_uid)
            archived = request.GET.get('archived', False)
            if archived:
                projects = Project.archived_objects
            else:
                projects = Project.objects

            project = get_object_or_404(projects, pk=project_uid)
            if network != project.network:
                raise ErrorBadRequest()
            queryset = projects.filter(uid=project_uid).annotate_for_user(self.user)
            if self.user != project.user and Member.objects.filter(network=network, user=self.user).exists():
                member = Member.objects.filter(network=network, user=self.user).first()
                queryset = get_privacy_filtered_results(member, queryset, self.user)
            project = queryset.first()
            if not project:
                raise ErrorPermissions()
            serializer = ProjectSerializer(instance=project, user=self.user)
            return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, network_uid, project_uid):
        name = None
        channel = None
        network = get_object_or_404(Network, pk=network_uid)
        project = get_object_or_404(Project, pk=project_uid)
        data = self.data.copy()
        archived = data.get('archived', False)

        if data.get('channel'):
            if not Channel.objects.filter(uid=data.get('channel')).exists():
                raise ErrorBadRequest("Invalid Channel")
            else:
                channel = Channel.objects.filter(uid=data.get('channel')).first()
        if project.network != network:
            raise ErrorBadRequest()
        name = data.get('name')
        content_privacy = data.get('content_privacy', None)
        custom_privacy = data.get('custom_privacy', None)
        if name:
            slug = slugify(name)

        project.custom_privacy = custom_privacy
        project.content_privacy = content_privacy
        if archived in ['True', 'true', True, 1, '1']:
            project.archived = True
        else:
            project.archived = False
        if name:
            project.name = name
            project.slug = slug
        if data.get('start_date', None):
            project.start_date = data.get('start_date', None)
        if data.get('end_date', None):
            project.end_date = data.get('end_date', None)
        project.channel = channel
        project.user = self.user
        project.network = network
        project.save()
        if project.archived:
            project = Project.archived_objects.filter(uid=project.uid).annotate_for_user(self.user).first()
        else:
            project = Project.objects.filter(uid=project.uid).annotate_for_user(self.user).first()

        serializer = ProjectSerializer(instance=project)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, network_uid, project_uid):
        network = get_object_or_404(Network, pk=network_uid)
        project = get_object_or_404(Project, pk=project_uid)
        if network != project.network:
            raise ErrorBadRequest()
        Issue.objects.filter(project=project, network=network).delete()
        project.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class IssueForUserListView(BaseView):
    """
    Lists all the todolists associated with the user.

    url: alpha/users/<username>/issues/

    form: folders.forms.FolderForm

    """

    serializer_class = IssueSerializer

    def get(self, request, username):
        user = get_object_or_404(User, username=username)
        queryset = Issue.objects.filter(type=Issue.Types.ISSUE.value).filter(Q(user=user) | Q(assignee=user))
        params = self.request.GET

        channel_uid = params.get("channel", None)
        network = params.get('network', None)
        if network:
            network = get_object_or_404(Network, uid=network)
        else:
            network = self.network
        if not network:
            raise ErrorBadRequest('network should be included')
        if network:
            queryset = queryset.filter(network=network)
            if channel_uid:
                channel = get_object_or_404(Channel, uid=channel_uid)
                if not channel.access == Channel.AccessTypes.Open.value:
                    if not ChannelMember.objects.filter(channel=channel, member__user=self.user,
                                                        state=ChannelMember.States.Active.value).exists():
                        raise ErrorPermissions()
                queryset = queryset.filter(channel=channel)
        if 'role' in params:
            search_pattern = '"role": "%s"' % (params['role'])
            queryset = queryset.filter(content_privacy__icontains=search_pattern)

        queryset = queryset.distinct()
        queryset = self.filter_results(queryset)
        queryset = queryset.annotate_for_user(self.user)
        queryset = queryset.order_by('folder__name')

        return self.paginate(queryset)

    def filter_results(self, queryset):

        params = self.request.GET
        filter_name = params.get('type', None)
        if filter_name:
            queryset = queryset.filter(type=Issue.Types.from_slug(filter_name))
        # Fulltext filter
        query = params.get('query', '')
        if query:
            queryset = queryset.filter(
                Q(title__icontains=query) |
                Q(description__icontains=query) |
                Q(tags__name__icontains=query))

        if 'today' in params:
            queryset = queryset.filter(status=Issue.Status.CLOSED.value, closed_date__date=datetime.now().date())
        if 'past' in params:
            queryset = queryset.filter(closed_date__date__lt=datetime.now().date(),
                                       status=Issue.Status.OPEN.value)
        if 'open' in params:
            queryset = queryset.filter(status=Issue.Status.OPEN.value)
        if 'closed' in params:
            closed = params.get('closed')
            if closed == 'Today':
                queryset = queryset.filter(closed_date__date=datetime.now().date())
            elif closed == 'Yesterday':
                filter_date = datetime.now() - timedelta(days=1)
                queryset = queryset.filter(closed_date__date=filter_date.date())
            elif closed == 'Last Week':
                today = date.today()
                weekday = today.weekday()
                start_delta = timedelta(days=weekday, weeks=1)
                start_of_week = today - start_delta
                end_of_week = start_of_week + timedelta(days=5)
                queryset = queryset.filter(
                    closed_date__date__range=[start_of_week, end_of_week])
            elif closed == 'Last Month':
                today = date.today()
                end_of_month = today - timedelta(days=today.day)
                start_of_month = end_of_month.replace(day=1)
                queryset = queryset.filter(
                    closed_date__date__range=[start_of_month, end_of_month])
            elif closed == 'All Time':
                queryset = queryset.filter(status=Issue.Status.CLOSED.value)

        if 'priority' in params:
            priority = params.get('priority')
            queryset = queryset.filter(priority=Issue.PriorityType.from_slug(priority))
        if 'status' in params:
            status = params.get('status')
            queryset = queryset.filter(status=Issue.Status.from_slug(status))
        if 'date' in params:
            created_date = dparser.parse(params.get('date'), fuzzy=True)
            queryset = queryset.filter(
                Q(created__date=created_date.date(), repeat_cycle=Issue.RepeatCycles.DAILY.value) |
                Q(one_off__date=created_date.date(), repeat_cycle=Issue.RepeatCycles.ONE_OFF.value)).order_by('created')

        if 'reminder' in params:
            uids = Reminder.objects.filter(
                user=self.user, content_uid__in=queryset.values_list('uid', flat=True),
                content_type=ContentType.objects.get_for_model(Issue)).values_list('content_uid', flat=True)
            queryset = Issue.objects.filter(uid__in=uids).annotate_for_user(self.user)
        if 'closedDate' in params:
            closed_date = dparser.parse(params.get('closedDate'), fuzzy=True)
            queryset = queryset.filter(closed_date__date=closed_date.date())
        if 'completed' in params:
            queryset = queryset.filter(closed_date__isnull=False)
        if 'project' in params:
            queryset = queryset.filter(project__slug=params.get('project'))
        if 'product' in params:
            queryset = queryset.filter(product__slug=params.get('product'))

        queryset = queryset.distinct().order_by('-closed_date')
        return queryset


class ProductIssueListView(BaseView):

    serializer_class = IssueSerializer

    def get(self, request, product_uid):

        if not self.user.is_authenticated:
            raise ErrorCredentials()
        else:
            product = get_object_or_404(Product, pk=product_uid)
        member = Member.objects.filter(user=self.user, network=product.network).first()
        if not member:
            raise ErrorPermissions()

        queryset = Issue.objects.filter(product=product, network=product.network)

        author_queryset = queryset.filter(user=self.user)

        queryset = get_privacy_filtered_results(member, queryset, self.user)
        queryset = queryset | author_queryset

        queryset = self.filter_results(queryset=queryset)
        queryset = queryset.annotate_for_user(self.user)
        return self.paginate(queryset)

    def filter_results(self, queryset):

        params = self.request.GET
        sorting = False

        filter_name = params.get('type', None)
        filter_conditions = []
        if filter_name:
            filter_conditions.append(Q(type=Issue.Types.from_slug(filter_name)))
            # queryset = queryset.filter(type=ToDo.Types.from_slug(filter_name))
        # queryset = queryset.filter(assignee=self.user)

        # Fulltext filter
        parent = params.get('parent', False)
        query = params.get('query', '')
        if query:
            if not parent:
                filter_conditions.append(
                    Q(title__icontains=query) |
                    Q(description__icontains=query) |
                    Q(tags__name__icontains=query))

                # queryset = queryset.filter(
                #     Q(title__icontains=query) |
                #     Q(description__icontains=query) |
                #     Q(tags__name__icontains=query))
            else:
                filter_conditions.append(Q(parent__isnull=True))
                filter_conditions.append(
                    Q(title__icontains=query) |
                    Q(description__icontains=query) |
                    Q(tags__name__icontains=query))
                # queryset = queryset.filter(parent__isnull=True).filter(
                #     Q(title__icontains=query) |
                #     Q(description__icontains=query) |
                #     Q(tags__name__icontains=query))

        if 'today' in params:
            filter_conditions.append(Q(status=Issue.Status.CLOSED.value, closed_date__date=datetime.now().date()))

            # queryset = queryset.filter(status=ToDo.Status.CLOSED.value, closed_date__date=datetime.now().date())
        if 'past' in params:
            today = date.today()
            weekday = today.weekday()
            start_delta = timedelta(days=weekday, weeks=1)
            start_of_week = today - start_delta
            end_of_week = start_of_week + timedelta(days=5)

            end_of_month = today - timedelta(days=today.day)
            filter_conditions.append(
                Q(status=Issue.Status.OPEN.value) &
                Q(repeat_cycle=Issue.RepeatCycles.DAILY.value, created__date__lt=datetime.now().date()) |
                Q(repeat_cycle=Issue.RepeatCycles.WEEKLY.value, created__date__lt=end_of_week) |
                Q(repeat_cycle=Issue.RepeatCycles.MONTHLY.value, created__date__lt=end_of_month) |
                Q(repeat_cycle=Issue.RepeatCycles.ONE_OFF.value, one_off__date__lt=today))

            # queryset = queryset.filter(status=ToDo.Status.OPEN.value).filter(
            #     Q(repeat_cycle=Issue.RepeatCycles.DAILY.value, created__date__lt=datetime.now().date()) |
            #     Q(repeat_cycle=Issue.RepeatCycles.WEEKLY.value, created__date__lt=end_of_week) |
            #     Q(repeat_cycle=Issue.RepeatCycles.MONTHLY.value, created__date__lt=end_of_month) |
            #     Q(repeat_cycle=Issue.RepeatCycles.ONE_OFF.value, one_off__date__lt=today))
        if 'open' in params:
            filter_conditions.append(Q(status=Issue.Status.OPEN.value))

            # queryset = queryset.filter(status=ToDo.Status.OPEN.value)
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
                filter_conditions.append(Q(status=Issue.Status.CLOSED.value))

                # queryset = queryset.filter(status=ToDo.Status.CLOSED.value)

        if 'priority' in params:
            priority = params.get('priority')
            filter_conditions.append(Q(priority=Issue.PriorityType.from_slug(priority)))

            # queryset = queryset.filter(priority=ToDo.PriorityType.from_slug(priority))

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

        channel = params.get('channel', None)
        if channel:
            filter_conditions.append(Q(channel_id=channel))

            # queryset = queryset.filter(channel_id=channel)

        if 'assigned' in params:
            filter_conditions.append(Q(assignee=self.user))

            # queryset = queryset.filter(assignee=self.user)

        if 'assigned_user' in params:
            filter_conditions.append(Q(assignee__username=params.get('assigned_user')))

            # queryset = queryset.filter(assignee__username=params.get('assigned_user'))

        if 'status' in params:
            status = params.get('status')
            filter_conditions.append(Q(status=Issue.Status.from_slug(status)))

            # queryset = queryset.filter(status=Issue.Status.from_slug(status))

        if 'date' in params:
            sorting = True
            created_date = dparser.parse(params.get('date'), fuzzy=True)
            end_of_month = created_date + relativedelta(day=1, months=+1, days=-1)
            start_of_month = created_date + relativedelta(day=1)

            weekday = created_date.weekday()
            start_delta = timedelta(days=weekday)
            start_of_week = created_date - start_delta
            end_of_week = start_of_week + timedelta(days=5)
            filter_conditions.append(
                Q(created__date=created_date.date(), repeat_cycle=Issue.RepeatCycles.DAILY.value) |
                Q(one_off__date=created_date.date(), repeat_cycle=Issue.RepeatCycles.ONE_OFF.value) |
                Q(open_date__range=[start_of_month, end_of_month],
                  repeat_cycle=Issue.RepeatCycles.MONTHLY.value) |
                Q(open_date__range=[start_of_week, end_of_week], repeat_cycle=Issue.RepeatCycles.WEEKLY.value))
            queryset = queryset.filter(reduce(lambda a, b: a & b, filter_conditions)) if filter_conditions else queryset
            queryset = queryset.distinct().order_by('repeat_cycle')
            return queryset
        queryset = queryset.filter(reduce(lambda a, b: a & b, filter_conditions)) if filter_conditions else queryset
        if 'reminder' in params:
            uids = Reminder.objects.filter(
                user=self.user, content_uid__in=queryset.values_list('uid', flat=True),
                content_type=ContentType.objects.get_for_model(Issue)).values_list('content_uid', flat=True)
            queryset = Issue.objects.filter(uid__in=uids).annotate_for_user(self.user)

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
