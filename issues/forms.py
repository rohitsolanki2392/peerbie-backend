import requests
# import json
import string

from urllib.parse import urlparse
from bs4 import BeautifulSoup
from django import forms
from django.utils.translation import ugettext as _
from django.contrib.auth.models import User
from issues.models import Issue, Attachment, Project
# from utils.forms.fields.datetime import TZAwareDateTimeField
from uploads.fields import MultipleUploadField
from uploads.models import Upload, Gallery
from django.contrib.contenttypes.models import ContentType
from networks.models import Channel, Member, Network
from network_settings.models import Location
from geo.models import City, State, Country, Address, Postcode, GeoDataSource
from api.exceptions import ErrorBadRequest
from payments.models import Currency

# from geo.models import City
from utils.helpers import validate_assign_reward

DATA_SOURCE = GeoDataSource.from_code('geonames')


class IssueForm(forms.Form):

    title = forms.CharField(widget=forms.Textarea, required=False)
    description = forms.CharField(widget=forms.Textarea, required=False)
    latitude = forms.FloatField(min_value=-90.0, max_value=90.0, required=False)
    longitude = forms.FloatField(min_value=-180.0, max_value=180.0, required=False)
    images = MultipleUploadField(max_uids=4, required=False)
    channel = forms.CharField(required=False)
    network = forms.CharField(required=False)
    member = forms.CharField(required=False)
    location = forms.CharField(required=False)
    attachmentType = forms.ChoiceField(
        choices=Attachment.AttachmentTypes.as_user_friendly_slugs(),
        initial=Attachment.AttachmentTypes.PHOTO.value,
        required=False
    )

    url = forms.URLField(required=False)

    type = forms.ChoiceField(
        choices=Issue.Types.as_user_friendly_slugs(),
        initial=Issue.Types.ISSUE.value,
        required=False
    )

    products = forms.CharField(required=False)
    project = forms.CharField(required=False)
    status = forms.ChoiceField(
        choices=Issue.Status.as_user_friendly_slugs(),
        required=False
    )
    priority = forms.ChoiceField(
        choices=Issue.PriorityType.as_user_friendly_slugs(),
        required=False,
        initial=Issue.PriorityType.NONE.value,
    )
    estimate = forms.IntegerField(required=False, initial=0)
    # elapsedTime = forms.IntegerField(required=False, initial=0)
    # developmentTime = forms.IntegerField(required=False, initial=0)
    # numberOfOpens = forms.IntegerField(required=False, initial=0)
    # openDate = TZAwareDateTimeField(required=False)
    # inProgressDate = TZAwareDateTimeField(required=False)
    # fixDate = TZAwareDateTimeField(required=False)
    # closedDate = TZAwareDateTimeField(required=False)
    version_number = forms.FloatField(required=False, initial=0)
    assigned_user = forms.CharField(required=False)
    repeat_cycle = forms.ChoiceField(
        choices=Issue.RepeatCycles.as_user_friendly_slugs(),
        initial=Issue.RepeatCycles.DAILY.value,
        required=False
    )
    one_off = forms.DateTimeField(required=False)
    estimated_time = forms.DateTimeField(required=False)
    repeat_freequency = forms.ChoiceField(
        choices=Issue.RepeatFreequency.as_user_friendly_slugs(),
        required=False
    )

    deal_size = forms.FloatField(initial=True, required=False)
    currency = forms.CharField(required=False)
    sales_channel = forms.ChoiceField(
        choices=Issue.SalesChannels.as_user_friendly_slugs(),
        initial=Issue.SalesChannels.NONE.value,
        required=False
    )
    deal_type = forms.ChoiceField(
        choices=Issue.DealTypes.as_user_friendly_slugs(),
        initial=Issue.DealTypes.NONE.value,
        required=False
    )
    customer_type = forms.ChoiceField(
        choices=Issue.CustomerTypes.as_user_friendly_slugs(),
        initial=Issue.CustomerTypes.NONE.value,
        required=False
    )
    street1 = forms.CharField(max_length=100, required=False)
    street2 = forms.CharField(max_length=100, required=False)
    city = forms.CharField(max_length=100, required=False)
    state = forms.CharField(max_length=100, required=False)
    zip_code = forms.CharField(max_length=100, required=False)
    country_code = forms.CharField(max_length=100, required=False)
    contact_number = forms.CharField(max_length=25, required=False)
    email = forms.EmailField(required=False)
    building_number = forms.CharField(max_length=250, required=False)
    unit = forms.CharField(max_length=250, required=False)

    FIELD_NAME_MAP = {
        'title': 'title',
        'description': 'description',
        'channel': 'channel',
        'estimate': 'estimate',
        'deal_size': 'deal_size',
        # 'currency': 'currency',
        'sales_channel': 'sales_channel',
        'deal_type': 'deal_type',
        'customer_type': 'customer_type',
        # 'fix_date': 'fixDate',
        # 'closed_date': 'closedDate',
        'repeat_cycle': 'repeat_cycle',
        'version_number': 'version_number',
        'network': 'network',
        'assignee': 'assigned_user',
        'one_off': 'one_off',
        'project': 'project',
        'estimated_time': 'estimated_time',
        'repeat_freequency': 'repeat_freequency'
    }

    def get_preview(self, url):
        image = None
        headers = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_11_5)\
            AppleWebKit/537.36 (KHTML, like Gecko) Chrome/50.0.2661.102 Safari/537.36'}

        html = requests.get(url, headers=headers).text
        soup = BeautifulSoup(html)

        if soup.head:
            title = soup.head.find('title')
        else:
            title = soup.find('title')
        if title:
            title = title.get_text().strip()
        description = soup.find('meta', attrs={'name': 'og:description'}) or soup.find(
            'meta', attrs={'property': 'description'}) or soup.find('meta', attrs={'name': 'description'})
        if description is not None and description.attrs.get('content'):
            description = description.attrs.get('content')
        else:
            description = ''
            for line in soup.body.findAll('p'):
                if len(line.text) > 25 and len(description) < 500:
                    description += line.get_text()

        img_list = soup.findAll('meta', {"property": 'og:image'})
        for og_image in img_list:
            if not og_image.get('content'):
                continue
            image = og_image['content']
        if image is None:
            for i in soup.body.findAll(lambda tag: tag.name in ['img']):
                if i.attrs.get('src', '').startswith('http') and not image:
                    image = i.attrs.get('src')
        parsed_uri = urlparse(url)
        domain = '{uri.scheme}://{uri.netloc}/'.format(uri=parsed_uri)
        return {'title': title, 'description': description, 'image': image, 'source': domain}

    def _load_initial(self):
        """Extract data from the instance into a dictionary"""
        for field_name, initial_name in self.FIELD_NAME_MAP.items():
            self.initial[initial_name] = getattr(self.instance, field_name)

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop('instance', None)

        # Do the normal initialization
        super(IssueForm, self).__init__(*args, **kwargs)

        # Prepopulate if the user passes an instance
        if self.instance is not None:
            self._load_initial()

    def remove_empty_fields(self, cleaned_data):
        """
        Remove fields that aren't required, so we don't get empty strings
        where we should get other defaults.
        """
        crap = []
        for field_name in cleaned_data:
            required = field_name in self.fields and self.fields[field_name].required

            if (field_name not in self.data) and (not required):
                crap.append(field_name)

        for field_name in crap:
            del cleaned_data[field_name]

        return cleaned_data

    def parse_address(self, issue):
        """
        Creates an Address instance and attach address to the network.
        """
        data = self.cleaned_data
        address = None
        street_1 = data.get('street1', None)
        unit = data.get('unit', None)
        building_number = data.get('building_number', None)
        street_2 = data.get('street2', '')
        city_name = data.get('city', None)
        state_name = data.get('state', None)
        zipcode = data.get('zip_code', None)
        country_code = data.get('country_code', None)
        country = Country.objects.filter(code=country_code).first()
        if not country:
            return issue
        try:
            if street_1 or street_2 or city_name or state_name or zipcode:
                if not street_1:
                    raise forms.ValidationError(_('Address Line 1 is required'))
                if not city_name:
                    raise forms.ValidationError(_('City is required'))
                if not state_name:
                    raise forms.ValidationError(_('State is required'))
                if not zipcode:
                    raise forms.ValidationError(_('ZipCode is required'))
            else:
                return issue
            try:
                state = self.get_state(state_name)
            except:
                raise forms.ValidationError(_('Invalid State.'))
            try:
                city = self.get_city(city_name, state)
            except:
                raise forms.ValidationError(_('Invalid City.'))
            if not Postcode.objects.filter(code=zipcode, country=country).exists():
                raise forms.ValidationError(_('Invalid ZipCode : %s') % zipcode)

            if Address.objects.filter(street1=street_1, street2=street_2, city=city, postcode=zipcode).exists():
                address = Address.objects.filter(street1=street_1, street2=street_2, city=city, postcode=zipcode)[0]
            else:
                address = Address()
                address.street1 = string.capwords(street_1)
                address.street2 = string.capwords(street_2)
                address.city = city
                address.unit = unit
                address.building_number = building_number
                address.postcode = zipcode
                address.source = DATA_SOURCE
                address.save()

        except Exception as exc:
            raise ErrorBadRequest(exc.message)
        issue.address = address
        return issue

    def get_city(self, city_name, state):
        city = None
        if City.objects.filter(name__iexact=city_name,
                               state=state, point__isnull=False,
                               verified=True, timezone__offset__isnull=False).exists():
            city = City.objects.filter(name__iexact=city_name, state=state,
                                       point__isnull=False, verified=True, timezone__offset__isnull=False)[0]
        else:
            raise ErrorBadRequest(_("Invalid City"))
        return city

    def get_state(self, state_name):
        state = None
        if State.objects.filter(name__iexact=state_name).exists():
            state = State.objects.filter(name__iexact=state_name)[0]
        elif State.objects.filter(code='US.' + state_name.strip()).exists():
            state = State.objects.get(code='US.' + state_name.strip())
        else:
            raise ErrorBadRequest(_("Invalid State"))
        return state

    def set_city_state(self, network):

        city_name = None
        state_name = None
        coverage = None
        if 'city' in self.cleaned_data:
            city_name = self.cleaned_data['city']
        if 'geostate' in self.cleaned_data:
            state_name = self.cleaned_data['geostate']
        if 'coverage' in self.cleaned_data:
            coverage = self.cleaned_data['coverage']
        if (coverage == 0):
            if not city_name and not state_name:
                raise ErrorBadRequest(_("City and State are required"))
            elif not city_name:
                raise ErrorBadRequest(_("City is required"))
            elif not state_name:
                raise ErrorBadRequest(_("State is required"))

        if (coverage == 1):
            if not state_name:
                raise ErrorBadRequest(_("State is required"))

        if state_name:
            network.geostate = self.get_state(state_name)
        if city_name:
            network.city = self.get_city(city_name, network.geostate)
        return network

    def clean(self):
        """
        Override.
        """
        # Pre-load cleaned data from initial, then get the new values
        cleaned_data = super(IssueForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)

        if 'repeat_cycle' in cleaned_data:
            cleaned_data['repeat_cycle'] = Issue.RepeatCycles.from_slug(cleaned_data['repeat_cycle'])
        else:
            cleaned_data['repeat_cycle'] = Issue.RepeatCycles.DAILY.value

        if 'repeat_freequency' in cleaned_data:
            cleaned_data['repeat_freequency'] = Issue.RepeatFreequency.from_slug(cleaned_data['repeat_freequency'])
        else:
            cleaned_data['repeat_freequency'] = 0

        if 'sales_channel' in cleaned_data:
            cleaned_data['sales_channel'] = Issue.SalesChannels.from_slug(cleaned_data['sales_channel'])
        else:
            cleaned_data['sales_channel'] = 0

        if 'deal_type' in cleaned_data:
            cleaned_data['deal_type'] = Issue.DealTypes.from_slug(cleaned_data['deal_type'])
        else:
            cleaned_data['deal_type'] = 0

        if 'customer_type' in cleaned_data:
            cleaned_data['customer_type'] = Issue.CustomerTypes.from_slug(cleaned_data['customer_type'])
        else:
            cleaned_data['customer_type'] = 0

        return cleaned_data

    def copy_values(self, issue):
        """
        Iterate over all the fields and decide what to copy from where
        """
        for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
            # Copy over values from cleaned_data if present
            if cleaned_name in self.cleaned_data:
                value = self.cleaned_data[cleaned_name]
                setattr(issue, field_name, value)
            # If initial is defined, reuse that value
            elif cleaned_name in self.initial:
                value = self.initial[cleaned_name]
                setattr(issue, field_name, value)
            # Worst case situation, just use the default
            elif cleaned_name in self.fields:
                value = self.fields[cleaned_name].initial
                setattr(issue, field_name, value)

    def clean_priority(self):
        """Clean product."""
        priority = self.cleaned_data.get('priority', None)
        if priority:
            self.cleaned_data['priority'] = Issue.PriorityType.from_slug(priority)
        return priority

    def clean_currency(self):
        """Clean product."""
        symbol = self.cleaned_data.get('currency', None)
        if symbol:
            if not Currency.objects.filter(symbol=symbol).exists():
                raise forms.ValidationError(_("Invalid Currency"))
            self.cleaned_data['currency'] = Currency.objects.get(symbol=symbol)
        return symbol

    def clean_project(self):
        """Clean project."""
        project = self.cleaned_data.get('project', None)
        if project:
            project = Project.objects.get(uid=project)
            self.cleaned_data['project'] = project
        return project

    def clean_status(self):
        """Clean product."""
        status = self.cleaned_data.get('status', None)
        if status:
            self.cleaned_data['status'] = Issue.Status.from_slug(status)
        return status

    def clean_url(self):
        url = self.cleaned_data.get('url', '')
        if url:
            try:
                headers = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_11_5)\
                AppleWebKit/537.36 (KHTML, like Gecko) Chrome/50.0.2661.102 Safari/537.36'}
                ret = requests.get(url, headers=headers)
            except:
                raise forms.ValidationError(_("'%s' is not a valid url") % url)
            if ret.status_code != 200:
                raise forms.ValidationError(_("'%s' is not a valid url") % url)
        return url

    def clean_channel(self):
        """Sets the channel from a uid sent by the app"""
        channel = self.cleaned_data.get('channel', None)

        if channel:
            if not Channel.objects.filter(uid=channel).exists():
                raise forms.ValidationError(_("Invalid Subnetwork"))
            else:
                return Channel.objects.get(uid=channel)
        return None

    def clean_network(self):
        """Sets the network from a uid sent by the app"""
        network = self.cleaned_data.get('network', None)

        if network:
            if not Network.objects.filter(uid=network).exists():
                raise forms.ValidationError(_("Invalid Network"))
            else:
                network = Network.objects.get(uid=network)
                self.cleaned_data['network'] = network
                return network
        return None

    def clean_assigned_user(self):
        """Sets the network from a uid sent by the app"""
        assignee = self.cleaned_data.get('assigned_user', None)

        if assignee:
            if not User.objects.filter(username=assignee).exists():
                raise forms.ValidationError(_("Invalid Assigned User"))
            else:
                assignee = User.objects.filter(username=assignee).first()
                self.cleaned_data['assigned_user'] = assignee
                return assignee
        return None

    def save(self):

        # If there's a previous instance, reuse that
        if self.instance:
            issue = self.instance
        else:
            issue = Issue()

        self.copy_values(issue)
        self.parse_address(issue)
        # self.set_point(issue)
        # self.set_upload(issue)
        if self.cleaned_data.get('type'):
            issue.type = Issue.Types.from_slug(self.cleaned_data['type'])

        if self.cleaned_data.get('priority'):
            issue.priority = Issue.PriorityType.from_slug(self.cleaned_data['priority'])

        if self.cleaned_data.get('currency'):
            issue.currency = Currency.objects.get(symbol=self.cleaned_data.get('currency'))

        if self.cleaned_data.get('status'):
            issue.status = Issue.Status.from_slug(self.cleaned_data['status'])
            if issue.status == Issue.Status.CLOSED.value:
                if issue.type == Issue.Types.TODO.value:
                    slug = 'closed-todo'
                else:
                    slug = 'closed-issue'
                validate_assign_reward.delay(instance_id=issue.uid, instance_type='Issue', slug=slug,
                                             user_id=issue.user_id, network_id=issue.network_id)

        return issue

    def save_m2m(self, instance):
        "This method needs to be called after the instance has been saved"
        try:
            images = self.data.getlist('images')
        except:
            images = self.data['images']
        # remove duplication without altering order
        images = [x for i, x in enumerate(images) if x not in images[i + 1:]]
        # If there's nothing to do, ignore
        if not images:
            return
        # Attachment.objects.filter(issue=instance).delete()
        Attachment.objects.filter(issue=instance).delete()
        content_type = ContentType.objects.get_for_model(instance)
        gallery, created = Gallery.objects.get_or_create(content_type=content_type, content_uid=instance.uid)

        for id in images:
            upload = Upload.objects.filter(uid=id)
            if upload.count() == 0:
                upload = Upload.objects.filter(uid=id)[0]
            else:
                if upload.filter(owner=instance.user).exists():
                    upload = upload.filter(owner=instance.user)
                upload = upload[0]
            if not Attachment.objects.filter(issue=instance, upload=upload).exists():
                photo = Attachment(issue=instance, upload=upload)
                photo.type = Attachment.AttachmentTypes.PHOTO.value
                photo.save()
                # if not GalleryItem.objects.filter(gallery__content_uid=instance.content_uid,
                #                                   image__uid=upload.uid,
                #                                   image__owner=instance.user).exists():
                #     gallery_item = GalleryItem(gallery=gallery, image=upload)
                #     gallery_item.save()

    def save_url(self, instance):
        # Attachment.objects.filter(issue=instance).delete()
        Attachment.objects.filter(issue=instance).delete()
        # if not instance.type == Issue.Types.EVENT.value:
        url = self.cleaned_data.get('url')
        attachment = Attachment(issue=instance)
        attachment.url = url
        attachment.type = Attachment.AttachmentTypes.URL.value
        attachment.preview = self.get_preview(url)
        attachment.save()

    def save_location(self, instance):
        location = self.cleaned_data.get('location')
        location = Location.objects.get(uid=location)
        Attachment.objects.filter(issue=instance).delete()
        if not Attachment.objects.filter(issue=instance, location=location).exists():
            attachment = Attachment(issue=instance)
            attachment.location = location
            attachment.type = Attachment.AttachmentTypes.LOCATION.value
            attachment.save()
        else:
            attachment = Attachment.objects.filter(issue=instance, location=location).first()

        network = instance.network
        if network and (not network.static_locations) and attachment.location not in network.locations.all():
                network.locations.add(attachment.location)
                network.save()

    def save_member(self, instance):
        member = self.cleaned_data.get('member')
        member = Member.objects.get(uid=member)
        Attachment.objects.filter(issue=instance).delete()
        # Attachment.objects.filter(
        #     issue=instance, type=Attachment.AttachmentTypes.MEMBER.value).exclude(member=member).delete()
        attachment = Attachment(issue=instance)
        attachment.member = member
        attachment.type = Attachment.AttachmentTypes.MEMBER.value
        attachment.save()

    def save_attachment(self, instance, attachment_type):
        "This method needs to be called after the instance has been saved"
        try:
            attachments = self.data.getlist(attachment_type)
        except:
            attachments = self.data[attachment_type]
        # remove duplication without altering order
        attachments = [x for i, x in enumerate(attachments) if x not in attachments[i + 1:]]
        # If there's nothing to do, ignore
        if not attachments:
            return
        Attachment.objects.filter(issue=instance).delete()

        for id in attachments:
            upload = Upload.objects.filter(uid=id)
            if upload.count() == 0:
                upload = Upload.objects.filter(uid=id)[0]
            else:
                if upload.filter(owner=instance.user).exists():
                    upload = upload.filter(owner=instance.user)
                upload = upload[0]
            attachment = Attachment(issue=instance, upload=upload)
            attachment.type = Attachment.AttachmentTypes.from_slug(attachment_type)
            attachment.save()


# class CustomerForm(IssueForm):
#     status = forms.ChoiceField(
#         choices=Customer.States.as_user_friendly_slugs(),
#         initial=Customer.States.NEW.value,
#         required=False
#     )

#     def clean_status(self):
#         """Clean product."""
#         status = self.cleaned_data.get('status', None)
#         if status:
#             self.cleaned_data['status'] = Customer.States.from_slug(status)
#         return status

#     def save(self):

#         # If there's a previous instance, reuse that
#         if self.instance:
#             customer = self.instance
#         else:
#             customer = Issue()

#         self.copy_values(customer)
#         customer.type = Customer.Types.from_slug('customer')

#         if self.cleaned_data.get('priority'):
#             customer.priority = Issue.PriorityType.from_slug(self.cleaned_data['priority'])

#         if self.cleaned_data.get('status'):
#             customer.status = Customer.States.from_slug(self.cleaned_data['status'])
#         return customer
