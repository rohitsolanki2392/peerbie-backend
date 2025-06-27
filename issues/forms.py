import codecs

import requests

# import json
import string

from urllib.parse import urlparse
from bs4 import BeautifulSoup
from django import forms
from django.utils.translation import ugettext as _
from django.contrib.auth.models import User
from issues.models import Issue, Attachment, Project, Customer, ToDo, Product

# from utils.forms.fields.datetime import TZAwareDateTimeField
from uploads.fields import MultipleUploadField
from uploads.models import Upload, Gallery, Video
from django.contrib.contenttypes.models import ContentType
from networks.models import Channel, Member, Network
from network_settings.models import Location
from geo.models import City, Address, GeoDataSource
from api.exceptions import ErrorBadRequest
from payments.models import Currency

# from geo.models import City
from utils.helpers import validate_assign_reward

DATA_SOURCE = GeoDataSource.from_code("geonames")


class IssueForm(forms.Form):

    title = forms.CharField(widget=forms.Textarea, required=False)
    description = forms.CharField(widget=forms.Textarea, required=False)
    latitude = forms.FloatField(min_value=-90.0, max_value=90.0, required=False)
    longitude = forms.FloatField(min_value=-180.0, max_value=180.0, required=False)
    images = MultipleUploadField(max_uids=10, required=False)
    channel = forms.CharField(required=False)
    network = forms.CharField(required=False)
    member = forms.CharField(required=False)
    location = forms.CharField(required=False)
    attachmentType = forms.ChoiceField(
        choices=Attachment.AttachmentTypes.as_user_friendly_slugs(),
        initial=Attachment.AttachmentTypes.PHOTO.value,
        required=False,
    )

    url = forms.URLField(required=False)

    type = forms.ChoiceField(
        choices=Issue.Types.as_user_friendly_slugs(),
        initial=Issue.Types.ISSUE.value,
        required=False,
    )

    products = forms.CharField(required=False)
    project = forms.CharField(required=False)
    status = forms.ChoiceField(
        choices=Issue.Status.as_user_friendly_slugs(), required=False
    )
    priority = forms.ChoiceField(
        choices=Issue.PriorityType.as_user_friendly_slugs(),
        required=False,
        initial=Issue.PriorityType.P1.value,
    )
    estimate = forms.FloatField(required=False, initial=0, min_value=0, max_value=500)
    version_number = forms.FloatField(
        required=False, initial=0, min_value=0, max_value=500
    )
    assigned_user = forms.CharField(required=False)
    repeat_cycle = forms.ChoiceField(
        choices=Issue.RepeatCycles.as_user_friendly_slugs(),
        initial=Issue.RepeatCycles.DAILY.value,
        required=False,
    )
    one_off = forms.DateTimeField(required=False)
    estimated_time = forms.DateTimeField(required=False)
    repeat_freequency = forms.ChoiceField(
        choices=Issue.RepeatFreequency.as_user_friendly_slugs(), required=False
    )

    deal_size = forms.FloatField(required=False)
    currency = forms.CharField(required=False)
    sales_channel = forms.ChoiceField(
        choices=Issue.SalesChannels.as_user_friendly_slugs(),
        initial=Issue.SalesChannels.NONE.value,
        required=False,
    )
    deal_type = forms.ChoiceField(
        choices=Issue.DealTypes.as_user_friendly_slugs(),
        initial=Issue.DealTypes.NONE.value,
        required=False,
    )
    customer_type = forms.ChoiceField(
        choices=Issue.CustomerTypes.as_user_friendly_slugs(),
        initial=Issue.CustomerTypes.NONE.value,
        required=False,
    )
    street1 = forms.CharField(max_length=100, required=False)
    street2 = forms.CharField(max_length=100, required=False)
    city_uid = forms.CharField(max_length=100, required=False)
    state_name = forms.CharField(max_length=100, required=False)
    zip_code = forms.CharField(max_length=100, required=False)
    country_code = forms.CharField(max_length=2, required=False)
    contact_number = forms.CharField(max_length=25, required=False)
    email = forms.EmailField(required=False)
    building_number = forms.CharField(max_length=250, required=False)
    unit = forms.CharField(max_length=250, required=False)
    contact_name = forms.CharField(max_length=75, required=False)

    FIELD_NAME_MAP = {
        "title": "title",
        "description": "description",
        "channel": "channel",
        "estimate": "estimate",
        "deal_size": "deal_size",
        # 'currency': 'currency',
        "sales_channel": "sales_channel",
        "deal_type": "deal_type",
        "customer_type": "customer_type",
        # 'fix_date': 'fixDate',
        # 'closed_date': 'closedDate',
        "repeat_cycle": "repeat_cycle",
        "version_number": "version_number",
        "network": "network",
        "assignee": "assigned_user",
        "one_off": "one_off",
        "project": "project",
        "estimated_time": "estimated_time",
        "repeat_freequency": "repeat_freequency",
    }

    def get_preview(self, url):
        image = None
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_11_5)\
            AppleWebKit/537.36 (KHTML, like Gecko) Chrome/50.0.2661.102 Safari/537.36"
        }

        html = requests.get(url, headers=headers).text
        soup = BeautifulSoup(html)

        if soup.head:
            title = soup.head.find("title")
        else:
            title = soup.find("title")
        if title:
            title = title.get_text().strip()
        description = (
            soup.find("meta", attrs={"name": "og:description"})
            or soup.find("meta", attrs={"property": "description"})
            or soup.find("meta", attrs={"name": "description"})
        )
        if description is not None and description.attrs.get("content"):
            description = description.attrs.get("content")
        else:
            description = ""
            for line in soup.body.findAll("p"):
                if len(line.text) > 25 and len(description) < 500:
                    description += line.get_text()

        img_list = soup.findAll("meta", {"property": "og:image"})
        for og_image in img_list:
            if not og_image.get("content"):
                continue
            image = og_image["content"]
        if image is None:
            for i in soup.body.findAll(lambda tag: tag.name in ["img"]):
                if i.attrs.get("src", "").startswith("http") and not image:
                    image = i.attrs.get("src")
        parsed_uri = urlparse(url)
        domain = "{uri.scheme}://{uri.netloc}/".format(uri=parsed_uri)
        return {
            "title": title,
            "description": description,
            "image": image,
            "source": domain,
        }

    def _load_initial(self):
        """Extract data from the instance into a dictionary"""
        for field_name, initial_name in self.FIELD_NAME_MAP.items():
            self.initial[initial_name] = getattr(self.instance, field_name)

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop("instance", None)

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
        street_1 = data.get("street1", "")
        unit = data.get("unit", None)
        building_number = data.get("building_number", None)
        street_2 = data.get("street2", "")
        city_uid = data.get("city_uid", None)
        state_name = data.get("state_name", None)
        zipcode = data.get("zip_code", None)
        contact_name = data.get("contact_name", None)
        contact_number = data.get("contact_number")
        email = data.get("email")
        country_code = data.get("country_code", None)

        # if street_1 or street_2:
        #     if not street_1:
        #         raise ErrorBadRequest('Address Line 1 is required')
        #     if not city_uid:
        #         raise ErrorBadRequest('City is required')
        #     if not city_uid:
        #         raise ErrorBadRequest('City Uid is required')
        if city_uid:
            try:
                City.objects.filter(uid=city_uid).exists()
            except:
                raise ErrorBadRequest("Invalid City Uid passed")

        try:
            city = City.objects.get(uid=city_uid) if city_uid else None
            address = Address()
            address.street1 = string.capwords(street_1)
            address.street2 = string.capwords(street_2)
            address.city = city
            address.unit = unit
            address.building_number = building_number
            address.postcode = zipcode
            address.source = DATA_SOURCE
            address.contact_number = contact_number
            address.email = email
            address.contact_name = contact_name
            address.country_code = country_code
            address.state_name = state_name
            if city:
                address.state_name = city.state.name
                address.country_code = city.country.code
            address.save()

        except Exception as exc:
            raise ErrorBadRequest(exc.message)
        issue.address = address
        return issue

    def clean(self):
        """
        Override.
        """
        # Pre-load cleaned data from initial, then get the new values
        cleaned_data = super(IssueForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)

        if "repeat_cycle" in cleaned_data:
            cleaned_data["repeat_cycle"] = Issue.RepeatCycles.from_slug(
                cleaned_data["repeat_cycle"]
            )
        else:
            cleaned_data["repeat_cycle"] = Issue.RepeatCycles.DAILY.value

        if "repeat_freequency" in cleaned_data:
            cleaned_data["repeat_freequency"] = Issue.RepeatFreequency.from_slug(
                cleaned_data["repeat_freequency"]
            )
        else:
            cleaned_data["repeat_freequency"] = 0

        if "sales_channel" in cleaned_data:
            cleaned_data["sales_channel"] = Issue.SalesChannels.from_slug(
                cleaned_data["sales_channel"]
            )
        else:
            cleaned_data["sales_channel"] = 0

        if "deal_type" in cleaned_data:
            cleaned_data["deal_type"] = Issue.DealTypes.from_slug(
                cleaned_data["deal_type"]
            )
        else:
            cleaned_data["deal_type"] = 0

        if "customer_type" in cleaned_data:
            cleaned_data["customer_type"] = Issue.CustomerTypes.from_slug(
                cleaned_data["customer_type"]
            )
        else:
            cleaned_data["customer_type"] = 0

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
        priority = self.cleaned_data.get("priority", None)
        if priority:
            self.cleaned_data["priority"] = Issue.PriorityType.from_slug(priority)
        return priority

    def clean_currency(self):
        """Clean product."""
        symbol = self.cleaned_data.get("currency", None)
        if symbol:
            if not Currency.objects.filter(symbol=symbol).exists():
                raise forms.ValidationError(_("Invalid Currency"))
            self.cleaned_data["currency"] = Currency.objects.get(symbol=symbol)
        return symbol

    def clean_project(self):
        """Clean project."""
        project = self.cleaned_data.get("project", None)
        if project:
            if Project.active_objects.filter(uid=project).exists():
                project = Project.active_objects.get(uid=project)
                self.cleaned_data["project"] = project
            else:
                raise forms.ValidationError(_("Invalid project"))
        return project

    def clean_status(self):
        """Clean product."""
        status = self.cleaned_data.get("status", None)
        if status:
            self.cleaned_data["status"] = Issue.Status.from_slug(status)
        return status

    def clean_url(self):
        url = self.cleaned_data.get("url", "")
        if url:
            try:
                headers = {
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_11_5)\
                AppleWebKit/537.36 (KHTML, like Gecko) Chrome/50.0.2661.102 Safari/537.36"
                }
                ret = requests.get(url, headers=headers)
            except:
                raise forms.ValidationError(_("'%s' is not a valid url") % url)
            # if ret.status_code != 200:
            #     raise forms.ValidationError(_("'%s' is not a valid url") % url)
        return url

    def clean_channel(self):
        """Sets the channel from a uid sent by the app"""
        channel = self.cleaned_data.get("channel", None)

        if channel:
            if not Channel.objects.filter(uid=channel).exists():
                raise forms.ValidationError(_("Invalid Subnetwork"))
            else:
                return Channel.objects.get(uid=channel)
        return None

    def clean_network(self):
        """Sets the network from a uid sent by the app"""
        network = self.cleaned_data.get("network", None)

        if network:
            if not Network.objects.filter(uid=network).exists():
                raise forms.ValidationError(_("Invalid Network"))
            else:
                network = Network.objects.get(uid=network)
                self.cleaned_data["network"] = network
                return network
        return None

    def clean_assigned_user(self):
        """Sets the network from a uid sent by the app"""
        assignee = self.cleaned_data.get("assigned_user", None)

        if assignee:
            if not User.objects.filter(profile__uid=assignee).exists():
                raise forms.ValidationError(_("Invalid Assigned User"))
            else:
                assignee = User.objects.filter(profile__uid=assignee).first()
                self.cleaned_data["assigned_user"] = assignee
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
        if self.cleaned_data.get("type"):
            issue.type = Issue.Types.from_slug(self.cleaned_data["type"])

        if self.cleaned_data.get("priority"):
            issue.priority = Issue.PriorityType.from_slug(self.cleaned_data["priority"])
        else:
            issue.priority = Issue.PriorityType.NONE.value

        if self.cleaned_data.get("currency"):
            issue.currency = Currency.objects.get(
                symbol=self.cleaned_data.get("currency")
            )

        if self.cleaned_data.get("status"):
            issue.status = Issue.Status.from_slug(self.cleaned_data["status"])
            if issue.status == Issue.Status.CLOSED.value:
                slug = "closed-issue"
                validate_assign_reward(
                    instance_id=str(issue.uid),
                    instance_type="Issue",
                    slug=slug,
                    user_id=issue.user_id,
                    network_id=str(issue.network_id),
                )

        return issue

    def save_m2m(self, instance):
        "This method needs to be called after the instance has been saved"
        try:
            images = self.data.getlist("images")
        except:
            images = self.data["images"]
        # remove duplication without altering order
        images = [x for i, x in enumerate(images) if x not in images[i + 1 :]]
        # If there's nothing to do, ignore
        if not images:
            return
        # Attachment.objects.filter(issue=instance).delete()
        Attachment.objects.filter(issue=instance).delete()
        content_type = ContentType.objects.get_for_model(instance)
        gallery, created = Gallery.objects.get_or_create(
            content_type=content_type, content_uid=instance.uid
        )

        for id in images:
            upload = Upload.objects.filter(uid=id)
            if upload.count() == 1:
                upload = Upload.objects.filter(uid=id)[0]
            else:
                if upload.filter(owner=instance.user).exists():
                    upload = upload.filter(owner=instance.user)
                if not upload:
                    return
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
        url = self.cleaned_data.get("url")
        attachment = Attachment(issue=instance)
        attachment.url = url
        attachment.type = Attachment.AttachmentTypes.URL.value
        attachment.preview = self.get_preview(url)
        attachment.save()

    def save_location(self, instance):
        location = self.cleaned_data.get("location")
        location = Location.objects.get(uid=location)
        Attachment.objects.filter(issue=instance).delete()
        if not Attachment.objects.filter(issue=instance, location=location).exists():
            attachment = Attachment(issue=instance)
            attachment.location = location
            attachment.type = Attachment.AttachmentTypes.LOCATION.value
            attachment.save()
        else:
            attachment = Attachment.objects.filter(
                issue=instance, location=location
            ).first()

        network = instance.network
        if (
            network
            and (not network.static_locations)
            and attachment.location not in network.locations.all()
        ):
            network.locations.add(attachment.location)
            network.save()

    def save_member(self, instance):
        member = self.cleaned_data.get("member")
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
        attachments = [
            x for i, x in enumerate(attachments) if x not in attachments[i + 1 :]
        ]
        # If there's nothing to do, ignore
        if not attachments:
            return
        Attachment.objects.filter(issue=instance).delete()

        for id in attachments:
            upload = Upload.objects.filter(uid=id)
            if upload.count() == 1:
                upload = Upload.objects.filter(uid=id)[0]
            else:
                if upload.filter(owner=instance.user).exists():
                    upload = upload.filter(owner=instance.user)
                upload = upload[0]
            attachment = Attachment(issue=instance, upload=upload)
            attachment.type = Attachment.AttachmentTypes.from_slug(attachment_type)
            attachment.save()


class CustomerForm(forms.Form):

    title = forms.CharField(widget=forms.Textarea, required=False)
    description = forms.CharField(widget=forms.Textarea, required=False)
    latitude = forms.FloatField(min_value=-90.0, max_value=90.0, required=False)
    longitude = forms.FloatField(min_value=-180.0, max_value=180.0, required=False)
    images = MultipleUploadField(max_uids=10, required=False)
    channel = forms.CharField(required=False)
    network = forms.CharField(required=False)
    member = forms.CharField(required=False)
    location = forms.CharField(required=False)
    attachmentType = forms.ChoiceField(
        choices=Attachment.AttachmentTypes.as_user_friendly_slugs(),
        initial=Attachment.AttachmentTypes.PHOTO.value,
        required=False,
    )

    url = forms.URLField(required=False)

    products = forms.CharField(required=False)
    status = forms.ChoiceField(
        choices=Customer.Status.as_user_friendly_slugs(), required=False
    )
    # estimate = forms.FloatField(required=False, initial=0, min_value=0)
    # version_number = forms.FloatField(required=False, initial=0)
    assigned_user = forms.CharField(required=False)

    deal_size = forms.FloatField(required=False)
    currency = forms.CharField(required=False)
    sales_channel = forms.ChoiceField(
        choices=Customer.SalesChannels.as_user_friendly_slugs(),
        initial=Customer.SalesChannels.NONE.value,
        required=False,
    )
    deal_type = forms.ChoiceField(
        choices=Customer.DealTypes.as_user_friendly_slugs(),
        initial=Customer.DealTypes.NONE.value,
        required=False,
    )
    customer_type = forms.ChoiceField(
        choices=Customer.CustomerTypes.as_user_friendly_slugs(),
        initial=Customer.CustomerTypes.NONE.value,
        required=False,
    )
    street1 = forms.CharField(max_length=100, required=False)
    street2 = forms.CharField(max_length=100, required=False)
    city_uid = forms.CharField(max_length=100, required=False)
    state_name = forms.CharField(max_length=100, required=False)
    zip_code = forms.CharField(max_length=100, required=False)
    country_code = forms.CharField(max_length=2, required=False)
    contact_number = forms.CharField(max_length=25, required=False)
    email = forms.EmailField(required=False)
    building_number = forms.CharField(max_length=250, required=False)
    unit = forms.CharField(max_length=250, required=False)
    contact_name = forms.CharField(max_length=75, required=False)
    priority = forms.ChoiceField(
        choices=Customer.PriorityType.as_user_friendly_slugs(),
        required=False,
        initial=Customer.PriorityType.P1.value,
    )

    FIELD_NAME_MAP = {
        "title": "title",
        "description": "description",
        "channel": "channel",
        # 'estimate': 'estimate',
        "deal_size": "deal_size",
        # 'currency': 'currency',
        "sales_channel": "sales_channel",
        "deal_type": "deal_type",
        "customer_type": "customer_type",
        # 'fix_date': 'fixDate',
        # 'closed_date': 'closedDate',
        # 'repeat_cycle': 'repeat_cycle',
        # 'version_number': 'version_number',
        "network": "network",
        "assignee": "assigned_user",
        "status": "status",
        "priority": "priority",
        # 'currency': 'currency',
        # 'one_off': 'one_off',
        # 'project': 'project',
        # 'estimated_time': 'estimated_time',
        # 'repeat_freequency': 'repeat_freequency'
    }

    def get_preview(self, url):
        image = None
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_11_5)\
            AppleWebKit/537.36 (KHTML, like Gecko) Chrome/50.0.2661.102 Safari/537.36"
        }

        html = requests.get(url, headers=headers).text
        soup = BeautifulSoup(html)

        if soup.head:
            title = soup.head.find("title")
        else:
            title = soup.find("title")
        if title:
            title = title.get_text().strip()
        description = (
            soup.find("meta", attrs={"name": "og:description"})
            or soup.find("meta", attrs={"property": "description"})
            or soup.find("meta", attrs={"name": "description"})
        )
        if description is not None and description.attrs.get("content"):
            description = description.attrs.get("content")
        else:
            description = ""
            for line in soup.body.findAll("p"):
                if len(line.text) > 25 and len(description) < 500:
                    description += line.get_text()

        img_list = soup.findAll("meta", {"property": "og:image"})
        for og_image in img_list:
            if not og_image.get("content"):
                continue
            image = og_image["content"]
        if image is None:
            for i in soup.body.findAll(lambda tag: tag.name in ["img"]):
                if i.attrs.get("src", "").startswith("http") and not image:
                    image = i.attrs.get("src")
        parsed_uri = urlparse(url)
        domain = "{uri.scheme}://{uri.netloc}/".format(uri=parsed_uri)
        return {
            "title": title,
            "description": description,
            "image": image,
            "source": domain,
        }

    def _load_initial(self):
        """Extract data from the instance into a dictionary"""
        for field_name, initial_name in self.FIELD_NAME_MAP.items():
            self.initial[initial_name] = getattr(self.instance, field_name)

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop("instance", None)

        # Do the normal initialization
        super(CustomerForm, self).__init__(*args, **kwargs)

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

    def parse_address(self, customer):
        """
        Creates an Address instance and attach address to the network.
        """
        data = self.cleaned_data
        address = None
        street_1 = data.get("street1", "")
        unit = data.get("unit", None)
        building_number = data.get("building_number", None)
        street_2 = data.get("street2", "")
        city_uid = data.get("city_uid", None)
        state_name = data.get("state_name", None)
        zipcode = data.get("zip_code", None)
        contact_name = data.get("contact_name", None)
        contact_number = data.get("contact_number")
        email = data.get("email")
        country_code = data.get("country_code", None)

        # if street_1 or street_2:
        #     if not street_1:
        #         raise ErrorBadRequest('Address Line 1 is required')
        #     if not city_uid:
        #         raise ErrorBadRequest('City is required')
        #     if not city_uid:
        #         raise ErrorBadRequest('City Uid is required')
        if city_uid:
            try:
                City.objects.filter(uid=city_uid).exists()
            except:
                raise ErrorBadRequest("Invalid City Uid passed")

        try:
            city = City.objects.get(uid=city_uid) if city_uid else None
            address = Address()
            address.street1 = string.capwords(street_1)
            address.street2 = string.capwords(street_2)
            address.city = city
            address.unit = unit
            address.building_number = building_number
            address.postcode = zipcode
            address.source = DATA_SOURCE
            address.contact_number = contact_number
            address.email = email
            address.contact_name = contact_name
            address.country_code = country_code
            address.state_name = state_name
            if city:
                address.state_name = city.state.name
                address.country_code = city.country.code
            address.save()

        except Exception as exc:
            raise ErrorBadRequest(exc.message)
        customer.address = address
        return customer

    def clean(self):
        """
        Override.
        """
        # Pre-load cleaned data from initial, then get the new values
        cleaned_data = super(CustomerForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)

        if "sales_channel" in cleaned_data:
            cleaned_data["sales_channel"] = Customer.SalesChannels.from_slug(
                cleaned_data["sales_channel"]
            )
        else:
            cleaned_data["sales_channel"] = 0

        if "deal_type" in cleaned_data:
            cleaned_data["deal_type"] = Customer.DealTypes.from_slug(
                cleaned_data["deal_type"]
            )
        else:
            cleaned_data["deal_type"] = 0

        if "customer_type" in cleaned_data:
            cleaned_data["customer_type"] = Customer.CustomerTypes.from_slug(
                cleaned_data["customer_type"]
            )
        else:
            cleaned_data["customer_type"] = 0

        if "priority" in cleaned_data:
            cleaned_data["priority"] = Customer.PriorityType.from_slug(
                cleaned_data["priority"]
            )
        else:
            cleaned_data["priority"] = 4

        if "status" in cleaned_data:
            cleaned_data["status"] = Customer.Status.from_slug(cleaned_data["status"])
        else:
            cleaned_data["status"] = 0

        return cleaned_data

    def copy_values(self, customer):
        """
        Iterate over all the fields and decide what to copy from where
        """
        for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
            # Copy over values from cleaned_data if present
            if cleaned_name in self.cleaned_data:
                value = self.cleaned_data[cleaned_name]
                setattr(customer, field_name, value)
            # If initial is defined, reuse that value
            elif cleaned_name in self.initial:
                value = self.initial[cleaned_name]
                setattr(customer, field_name, value)
            # Worst case situation, just use the default
            elif cleaned_name in self.fields:
                value = self.fields[cleaned_name].initial
                setattr(customer, field_name, value)

    def clean_currency(self):
        """Clean product."""
        symbol = self.cleaned_data.get("currency", None)
        if symbol:
            if not Currency.objects.filter(symbol=symbol).exists():
                raise forms.ValidationError(_("Invalid Currency"))
            self.cleaned_data["currency"] = Currency.objects.get(symbol=symbol)
        return symbol

    def clean_status(self):
        """Clean product."""
        status = self.cleaned_data.get("status", None)
        if status:
            self.cleaned_data["status"] = Customer.Status.from_slug(status)
        return status

    def clean_url(self):
        url = self.cleaned_data.get("url", "")
        if url:
            try:
                headers = {
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_11_5)\
                AppleWebKit/537.36 (KHTML, like Gecko) Chrome/50.0.2661.102 Safari/537.36"
                }
                ret = requests.get(url, headers=headers)
            except:
                raise forms.ValidationError(_("'%s' is not a valid url") % url)
            # if ret.status_code != 200:
            #     raise forms.ValidationError(_("'%s' is not a valid url") % url)
        return url

    def clean_channel(self):
        """Sets the channel from a uid sent by the app"""
        channel = self.cleaned_data.get("channel", None)

        if channel:
            if not Channel.objects.filter(uid=channel).exists():
                raise forms.ValidationError(_("Invalid Subnetwork"))
            else:
                return Channel.objects.get(uid=channel)
        return None

    def clean_network(self):
        """Sets the network from a uid sent by the app"""
        network = self.cleaned_data.get("network", None)

        if network:
            if not Network.objects.filter(uid=network).exists():
                raise forms.ValidationError(_("Invalid Network"))
            else:
                network = Network.objects.get(uid=network)
                self.cleaned_data["network"] = network
                return network
        return None

    def clean_assigned_user(self):
        """Sets the network from a uid sent by the app"""
        assignee = self.cleaned_data.get("assigned_user", None)

        if assignee:
            if not User.objects.filter(profile__uid=assignee).exists():
                raise forms.ValidationError(_("Invalid Assigned User"))
            else:
                assignee = User.objects.filter(profile__uid=assignee).first()
                self.cleaned_data["assigned_user"] = assignee
                return assignee
        return None

    def save(self):

        # If there's a previous instance, reuse that
        if self.instance:
            customer = self.instance
        else:
            customer = Customer()

        self.copy_values(customer)
        self.parse_address(customer)
        if self.cleaned_data.get("currency"):
            customer.currency = Currency.objects.get(
                symbol=self.cleaned_data.get("currency")
            )

        # if self.cleaned_data.get('priority'):
        #     customer.priority = Customer.PriorityType.from_slug(self.cleaned_data['priority'])
        # else:
        #     customer.priority = Customer.PriorityType.NONE.value

        # if self.cleaned_data.get('status'):
        #     customer.status = Customer.Status.from_slug(self.cleaned_data['status'])
        return customer

    def save_m2m(self, instance):
        "This method needs to be called after the instance has been saved"
        try:
            images = self.data.getlist("images")
        except:
            images = self.data["images"]
        # remove duplication without altering order
        images = [x for i, x in enumerate(images) if x not in images[i + 1 :]]
        # If there's nothing to do, ignore
        if not images:
            return
        # Attachment.objects.filter(customer=instance).delete()
        Attachment.objects.filter(customer=instance).delete()
        content_type = ContentType.objects.get_for_model(instance)
        gallery, created = Gallery.objects.get_or_create(
            content_type=content_type, content_uid=instance.uid
        )

        for id in images:
            upload = Upload.objects.filter(uid=id)
            if upload.count() == 1:
                upload = Upload.objects.filter(uid=id)[0]
            else:
                if upload.filter(owner=instance.user).exists():
                    upload = upload.filter(owner=instance.user)
                if not upload:
                    return
                upload = upload[0]
            if not Attachment.objects.filter(customer=instance, upload=upload).exists():
                photo = Attachment(customer=instance, upload=upload)
                photo.type = Attachment.AttachmentTypes.PHOTO.value
                photo.save()
                # if not GalleryItem.objects.filter(gallery__content_uid=instance.content_uid,
                #                                   image__uid=upload.uid,
                #                                   image__owner=instance.user).exists():
                #     gallery_item = GalleryItem(gallery=gallery, image=upload)
                #     gallery_item.save()

    def save_url(self, instance):
        # Attachment.objects.filter(customer=instance).delete()
        Attachment.objects.filter(customer=instance).delete()
        # if not instance.type == Issue.Types.EVENT.value:
        url = self.cleaned_data.get("url")
        attachment = Attachment(customer=instance)
        attachment.url = url
        attachment.type = Attachment.AttachmentTypes.URL.value
        attachment.preview = self.get_preview(url)
        attachment.save()

    def save_location(self, instance):
        location = self.cleaned_data.get("location")
        location = Location.objects.get(uid=location)
        Attachment.objects.filter(customer=instance).delete()
        if not Attachment.objects.filter(customer=instance, location=location).exists():
            attachment = Attachment(customer=instance)
            attachment.location = location
            attachment.type = Attachment.AttachmentTypes.LOCATION.value
            attachment.save()
        else:
            attachment = Attachment.objects.filter(
                customer=instance, location=location
            ).first()

        network = instance.network
        if (
            network
            and (not network.static_locations)
            and attachment.location not in network.locations.all()
        ):
            network.locations.add(attachment.location)
            network.save()

    def save_member(self, instance):
        member = self.cleaned_data.get("member")
        member = Member.objects.get(uid=member)
        Attachment.objects.filter(customer=instance).delete()
        # Attachment.objects.filter(
        #     customer=instance, type=Attachment.AttachmentTypes.MEMBER.value).exclude(member=member).delete()
        attachment = Attachment(customer=instance)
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
        attachments = [
            x for i, x in enumerate(attachments) if x not in attachments[i + 1 :]
        ]
        # If there's nothing to do, ignore
        if not attachments:
            return
        Attachment.objects.filter(customer=instance).delete()

        for id in attachments:
            upload = Upload.objects.filter(uid=id)
            if upload.count() == 1:
                upload = Upload.objects.filter(uid=id)[0]
            else:
                if upload.filter(owner=instance.user).exists():
                    upload = upload.filter(owner=instance.user)
                upload = upload[0]
            attachment = Attachment(customer=instance, upload=upload)
            attachment.type = Attachment.AttachmentTypes.from_slug(attachment_type)
            attachment.save()


class ToDoForm(forms.Form):

    title = forms.CharField(widget=forms.Textarea, required=False)
    description = forms.CharField(widget=forms.Textarea, required=False)
    latitude = forms.FloatField(min_value=-90.0, max_value=90.0, required=False)
    longitude = forms.FloatField(min_value=-180.0, max_value=180.0, required=False)
    images = MultipleUploadField(max_uids=10, required=False)
    channel = forms.CharField(required=False)
    network = forms.CharField(required=False)
    member = forms.CharField(required=False)
    location = forms.CharField(required=False)
    attachmentType = forms.ChoiceField(
        choices=Attachment.AttachmentTypes.as_user_friendly_slugs(),
        initial=Attachment.AttachmentTypes.PHOTO.value,
        required=False,
    )

    url = forms.URLField(required=False)

    type = forms.ChoiceField(
        choices=ToDo.Types.as_user_friendly_slugs(),
        initial=ToDo.Types.TODO.value,
        required=False,
    )

    products = forms.CharField(required=False)
    project = forms.CharField(required=False)
    status = forms.ChoiceField(
        choices=ToDo.Status.as_user_friendly_slugs(), required=False
    )
    priority = forms.ChoiceField(
        choices=ToDo.PriorityType.as_user_friendly_slugs(),
        required=False,
        initial=ToDo.PriorityType.P1.value,
    )
    estimate = forms.FloatField(required=False, initial=0, min_value=0)
    version_number = forms.FloatField(required=False, initial=0)
    # assigned_user = forms.CharField(required=False)
    repeat_cycle = forms.ChoiceField(
        choices=ToDo.RepeatCycles.as_user_friendly_slugs(),
        initial=ToDo.RepeatCycles.DAILY.value,
        required=False,
    )
    one_off = forms.DateTimeField(required=False)
    estimated_time = forms.DateTimeField(required=False)
    repeat_freequency = forms.ChoiceField(
        choices=ToDo.RepeatFreequency.as_user_friendly_slugs(), required=False
    )
    order = forms.IntegerField(required=False)
    start_time = forms.DateTimeField(required=False)
    outcome = forms.ChoiceField(
        initial=ToDo.OutcomeTypes.NONE.value,
        choices=ToDo.OutcomeTypes.as_user_friendly_slugs(),
        required=False,
    )

    FIELD_NAME_MAP = {
        "title": "title",
        "description": "description",
        "channel": "channel",
        "estimate": "estimate",
        "repeat_cycle": "repeat_cycle",
        "version_number": "version_number",
        "network": "network",
        # "assignee": "assigned_user",
        "one_off": "one_off",
        "project": "project",
        "estimated_time": "estimated_time",
        "start_time": "start_time",
        "repeat_freequency": "repeat_freequency",
        "status": "status",
        "order": "order",
        "outcome": "outcome",
    }

    def get_preview(self, url):
        image = None
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_11_5)\
            AppleWebKit/537.36 (KHTML, like Gecko) Chrome/50.0.2661.102 Safari/537.36"
        }

        html = requests.get(url, headers=headers).text
        soup = BeautifulSoup(html)

        if soup.head:
            title = soup.head.find("title")
        else:
            title = soup.find("title")
        if title:
            title = title.get_text().strip()
        description = (
            soup.find("meta", attrs={"name": "og:description"})
            or soup.find("meta", attrs={"property": "description"})
            or soup.find("meta", attrs={"name": "description"})
        )
        if description is not None and description.attrs.get("content"):
            description = description.attrs.get("content")
        else:
            description = ""
            for line in soup.body.findAll("p"):
                if len(line.text) > 25 and len(description) < 500:
                    description += line.get_text()

        img_list = soup.findAll("meta", {"property": "og:image"})
        for og_image in img_list:
            if not og_image.get("content"):
                continue
            image = og_image["content"]
        if image is None:
            for i in soup.body.findAll(lambda tag: tag.name in ["img"]):
                if i.attrs.get("src", "").startswith("http") and not image:
                    image = i.attrs.get("src")
        parsed_uri = urlparse(url)
        domain = "{uri.scheme}://{uri.netloc}/".format(uri=parsed_uri)
        return {
            "title": title,
            "description": description,
            "image": image,
            "source": domain,
        }

    def _load_initial(self):
        """Extract data from the instance into a dictionary"""
        for field_name, initial_name in self.FIELD_NAME_MAP.items():
            self.initial[initial_name] = getattr(self.instance, field_name)

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop("instance", None)

        # Do the normal initialization
        super(ToDoForm, self).__init__(*args, **kwargs)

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

    def clean(self):
        """
        Override.
        """
        # Pre-load cleaned data from initial, then get the new values
        cleaned_data = super(ToDoForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)

        if "repeat_cycle" in cleaned_data:
            cleaned_data["repeat_cycle"] = ToDo.RepeatCycles.from_slug(
                cleaned_data["repeat_cycle"]
            )
        else:
            cleaned_data["repeat_cycle"] = ToDo.RepeatCycles.DAILY.value

        if "repeat_freequency" in cleaned_data:
            cleaned_data["repeat_freequency"] = ToDo.RepeatFreequency.from_slug(
                cleaned_data["repeat_freequency"]
            )
        else:
            cleaned_data["repeat_freequency"] = 0

        if "outcome" in cleaned_data:
            cleaned_data["outcome"] = ToDo.OutcomeTypes.from_slug(
                cleaned_data["outcome"]
            )
        else:
            cleaned_data["outcome"] = 0

        return cleaned_data

    def copy_values(self, todo):
        """
        Iterate over all the fields and decide what to copy from where
        """
        for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
            # Copy over values from cleaned_data if present
            if cleaned_name in self.cleaned_data:
                value = self.cleaned_data[cleaned_name]
                setattr(todo, field_name, value)
            # If initial is defined, reuse that value
            elif cleaned_name in self.initial:
                value = self.initial[cleaned_name]
                setattr(todo, field_name, value)
            # Worst case situation, just use the default
            elif cleaned_name in self.fields:
                value = self.fields[cleaned_name].initial
                setattr(todo, field_name, value)

    def clean_priority(self):
        """Clean product."""
        priority = self.cleaned_data.get("priority", None)
        if priority:
            self.cleaned_data["priority"] = ToDo.PriorityType.from_slug(priority)
        return priority

    def clean_project(self):
        """Clean project."""
        project = self.cleaned_data.get("project", None)
        if project:
            if Project.active_objects.filter(uid=project).exists():
                project = Project.active_objects.get(uid=project)
                self.cleaned_data["project"] = project
            else:
                raise forms.ValidationError(_("Invalid project"))
        return project

    # def clean_status(self):
    #     """Clean product."""
    #     status = self.cleaned_data.get('status', None)
    #     if status:
    #         self.cleaned_data['status'] = ToDo.Status.from_slug(status)
    #     return status

    def clean_url(self):
        url = self.cleaned_data.get("url", "")
        if not url and "url" in self.data:
            url = self.data["url"]
        if url:
            try:
                headers = {
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_11_5)\
                AppleWebKit/537.36 (KHTML, like Gecko) Chrome/50.0.2661.102 Safari/537.36"
                }
                ret = requests.get(url, headers=headers)
            except:
                raise forms.ValidationError(_("'%s' is not a valid url") % url)
            # if ret.status_code != 200:
            #     raise forms.ValidationError(_("'%s' is not a valid url") % url)
        return url

    def clean_channel(self):
        """Sets the channel from a uid sent by the app"""
        channel = self.cleaned_data.get("channel", None)

        if channel:
            if not Channel.objects.filter(uid=channel).exists():
                raise forms.ValidationError(_("Invalid Subnetwork"))
            else:
                return Channel.objects.get(uid=channel)
        return None

    def clean_network(self):
        """Sets the network from a uid sent by the app"""
        network = self.cleaned_data.get("network", None)

        if network:
            if not Network.objects.filter(uid=network).exists():
                raise forms.ValidationError(_("Invalid Network"))
            else:
                network = Network.objects.get(uid=network)
                self.cleaned_data["network"] = network
                return network
        return None

    # def clean_assigned_user(self):
    #     """Sets the network from a uid sent by the app"""
    #     assignee = self.cleaned_data.get("assigned_user", None)
    #
    #     if assignee:
    #         if not User.objects.filter(profile__uid=assignee).exists():
    #             raise forms.ValidationError(_("Invalid Assigned User"))
    #         else:
    #             assignee = User.objects.filter(profile__uid=assignee).first()
    #             self.cleaned_data["assigned_user"] = assignee
    #             return assignee
    #     return None

    def save(self):

        # If there's a previous instance, reuse that
        if self.instance:
            todo = self.instance
        else:
            todo = ToDo()

        self.copy_values(todo)
        if self.cleaned_data.get("type"):
            todo.type = ToDo.Types.from_slug(self.cleaned_data["type"])

        if self.cleaned_data.get("priority"):
            todo.priority = ToDo.PriorityType.from_slug(self.cleaned_data["priority"])
        else:
            todo.priority = ToDo.PriorityType.NONE.value

        if self.cleaned_data.get("status"):
            todo.status = ToDo.Status.from_slug(self.cleaned_data["status"])
            if todo.status == ToDo.Status.CLOSED.value:
                slug = "closed-todo"
                validate_assign_reward(
                    instance_id=str(todo.uid),
                    instance_type="ToDo",
                    slug=slug,
                    user_id=todo.user_id,
                    network_id=str(todo.network_id),
                )

        return todo

    def save_m2m(self, instance):
        "This method needs to be called after the instance has been saved"
        try:
            images = self.data.getlist("images")
        except:
            images = self.data["images"]
        # remove duplication without altering order
        images = [x for i, x in enumerate(images) if x not in images[i + 1 :]]
        # If there's nothing to do, ignore
        if not images:
            return
        # Attachment.objects.filter(issue=instance).delete()
        Attachment.objects.filter(todo=instance).delete()
        content_type = ContentType.objects.get_for_model(instance)
        gallery, created = Gallery.objects.get_or_create(
            content_type=content_type, content_uid=instance.uid
        )

        for id in images:
            upload = Upload.objects.filter(uid=id)
            if upload.count() == 1:
                upload = Upload.objects.filter(uid=id)[0]
            else:
                if upload.filter(owner=instance.user).exists():
                    upload = upload.filter(owner=instance.user)
                if not upload:
                    return
                upload = upload[0]
            if not Attachment.objects.filter(todo=instance, upload=upload).exists():
                photo = Attachment(todo=instance, upload=upload)
                photo.type = Attachment.AttachmentTypes.PHOTO.value
                photo.save()
                # if not GalleryItem.objects.filter(gallery__content_uid=instance.content_uid,
                #                                   image__uid=upload.uid,
                #                                   image__owner=instance.user).exists():
                #     gallery_item = GalleryItem(gallery=gallery, image=upload)
                #     gallery_item.save()

    def save_url(self, instance):
        # Attachment.objects.filter(issue=instance).delete()
        Attachment.objects.filter(todo=instance).delete()
        # if not instance.type == Issue.Types.EVENT.value:
        url = self.cleaned_data.get("url")
        if not url and "url" in self.data:
            url = self.data["url"]

        attachment = Attachment(todo=instance)
        attachment.url = url
        attachment.type = Attachment.AttachmentTypes.URL.value
        attachment.preview = self.get_preview(url)
        attachment.save()

    def save_location(self, instance):
        location = self.cleaned_data.get("location")
        if not location and "location" in self.data:
            location = self.data["location"]
        location = Location.objects.get(uid=location)
        Attachment.objects.filter(todo=instance).delete()
        if not Attachment.objects.filter(todo=instance, location=location).exists():
            attachment = Attachment(todo=instance)
            attachment.location = location
            attachment.type = Attachment.AttachmentTypes.LOCATION.value
            attachment.save()
        else:
            attachment = Attachment.objects.filter(
                todo=instance, location=location
            ).first()

        network = instance.network
        if (
            network
            and (not network.static_locations)
            and attachment.location not in network.locations.all()
        ):
            network.locations.add(attachment.location)
            network.save()

    def save_member(self, instance):
        member = self.cleaned_data.get("member")
        if not member and "member" in self.data:
            member = self.data["member"]
        member = Member.objects.get(uid=member)
        Attachment.objects.filter(todo=instance).delete()
        # Attachment.objects.filter(
        #     issue=instance, type=Attachment.AttachmentTypes.MEMBER.value).exclude(member=member).delete()
        attachment = Attachment(todo=instance)
        attachment.member = member
        attachment.type = Attachment.AttachmentTypes.MEMBER.value
        attachment.save()

    def save_video(self, instance):
        video_uids = self.data.get("video_uids").split('|')
        Attachment.objects.filter(todo=instance, type = Attachment.AttachmentTypes.VIDEO.value).delete()
        for video_uid in video_uids:
            attachment = Attachment(todo=instance)
            attachment.video = Video.objects.filter(uid=video_uid).first()
            attachment.type = Attachment.AttachmentTypes.VIDEO.value
            attachment.save()

    def save_attachment(self, instance, attachment_type):
        "This method needs to be called after the instance has been saved"
        try:
            attachments = self.data.getlist(attachment_type)
        except:
            attachments = self.data[attachment_type]
        # remove duplication without altering order
        attachments = [
            x for i, x in enumerate(attachments) if x not in attachments[i + 1 :]
        ]
        # If there's nothing to do, ignore
        if not attachments:
            return
        Attachment.objects.filter(todo=instance).delete()

        for id in attachments:
            upload = Upload.objects.filter(uid=id)
            if upload.count() == 1:
                upload = Upload.objects.filter(uid=id)[0]
            else:
                if upload.filter(owner=instance.user).exists():
                    upload = upload.filter(owner=instance.user)
                upload = upload[0]
            attachment = Attachment(todo=instance, upload=upload)
            attachment.type = Attachment.AttachmentTypes.from_slug(attachment_type)
            attachment.save()


class CustomerCSVGenerateForm(forms.Form):

    network = forms.CharField(
        label="Network",
        widget=forms.TextInput(attrs={"class": "vForeignKeyRawIdAdminField"}),
        required=True,
    )

    product = forms.ModelMultipleChoiceField(
        queryset=Product.objects.all(), label="product", required=False
    )
    customer_type = forms.ChoiceField(
        choices=Customer.CustomerTypes.as_user_friendly_slugs(),
        label="customer_type",
        required=False,
    )
    customer_status = forms.ChoiceField(
        choices=Customer.Status.as_user_friendly_slugs(),
        label="customer_status",
        required=False,
    )
    deal_type = forms.ChoiceField(
        choices=Customer.DealTypes.as_user_friendly_slugs(),
        label="deal_type",
        required=False,
    )
    deal_size = forms.DecimalField(label="deal_size", required=False)
    currency = forms.ModelMultipleChoiceField(
        queryset=Currency.objects.all(), label="currency", required=False
    )

    class Media:
        js = ("admin/js/admin/RelatedObjectLookups.js",)


class CustomerAdminImportForm(forms.Form):
    data_dict = {
        "title": "title",
        "description": "description",
        "assignee": "9012345780",
        "priority": "P1",
        "products": "products",
        "status": "customer_status",
        "customer_type": "customer_type",
        "deal_type": "deal_type",
        "deal_size": "deal_size",
        "currency": "currency",
        "contact_number": "contact_number",
        "contact_name": "contact_name",
        "contact_email": "contact_email@example.com",
    }
    network = forms.CharField(
        label="Network",
        widget=forms.TextInput(attrs={"class": "vForeignKeyRawIdAdminField"}),
        required=True,
    )
    csv_file = forms.FileField(label="CSV File")

    class Media:
        js = ("admin/js/admin/RelatedObjectLookups.js",)

    def clean_csv_file(self):
        import csv

        csv_file = self.cleaned_data["csv_file"]

        try:
            csv.Sniffer().sniff(csv_file.read(102400).decode("UTF-8"))
            csv_file.seek(0)
        except Exception as e:
            print(e)
            raise forms.ValidationError("Upload a valid CSV file!")
        try:
            records = csv.DictReader(
                codecs.iterdecode(self.cleaned_data["csv_file"], "utf-8")
            )
        except Exception as e:
            raise forms.ValidationError(e.message)
        try:
            no_of_fields = len(records.fieldnames)
        except Exception as e:
            raise forms.ValidationError(e.message)
        if not all(i in records.fieldnames for i in list(self.data_dict.keys())):
            raise forms.ValidationError(_("Please use the default CSV template!"))
        for row in records:
            if "".join(row.values()):
                if len(row) > no_of_fields:
                    raise forms.ValidationError(
                        _("Line Number: %d :- Extra Column!!") % (records.line_num - 1,)
                    )
                if len(row["contact_email"]) > 75:
                    raise forms.ValidationError(
                        _("Line Number: %d :- Email length greater than 75!!")
                        % (records.line_num - 1,)
                    )
                if len(row["assignee"]) <= 10:
                    raise forms.ValidationError(
                        _(
                            "Line Number: %d :- Invalid phone number(Should contain countrycode) Eg:19015145784, 1: country code, 19015145784 - phone no"
                        )
                        % (records.line_num - 1,)
                    )
        return csv_file