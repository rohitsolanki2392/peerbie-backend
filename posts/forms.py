import requests

# import json
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from django import forms
from decimal import Decimal
from django.utils.translation import ugettext as _
from posts.models import Post, Category, PostAttachment, Choice, Vote
from uploads.fields import MultipleUploadField
from uploads.models import Upload, Gallery, GalleryItem, Video
from django.contrib.contenttypes.models import ContentType
from networks.models import Channel, Member, Network
from network_settings.models import Location, Checkin
from issues.models import Project
from geo.models import City


class PostForm(forms.Form):

    title = forms.CharField(widget=forms.Textarea, required=False)
    body = forms.CharField(widget=forms.Textarea, required=False)
    # content_type = forms.CharField(widget=forms.Textarea, required=False)
    # content_uid = forms.CharField(widget=forms.Textarea, required=False)
    upload = MultipleUploadField(max_uids=1, required=False)
    state = forms.ChoiceField(
        choices=Post.States.as_user_friendly_slugs(),
        initial=Post.States.DRAFT.value,
        required=False,
    )
    latitude = forms.FloatField(min_value=-90.0, max_value=90.0, required=False)
    longitude = forms.FloatField(min_value=-180.0, max_value=180.0, required=False)
    rating = forms.IntegerField(initial=0, required=False, min_value=1, max_value=10)
    # pinned = forms.BooleanField(required=False, initial=False)
    images = MultipleUploadField(max_uids=10, required=False)
    channel = forms.CharField(required=False)
    network = forms.CharField(required=False)
    project = forms.CharField(required=False)

    category = forms.CharField(required=True)
    location = forms.CharField(required=False)
    member = forms.CharField(required=False)
    attachment_type = forms.ChoiceField(
        choices=PostAttachment.AttachmentTypes.as_user_friendly_slugs(),
        initial=PostAttachment.AttachmentTypes.PHOTO.value,
        required=False,
    )

    url = forms.URLField(required=False)
    shareable = forms.BooleanField(initial=True, required=False)
    commentable = forms.BooleanField(initial=True, required=False)

    type = forms.ChoiceField(
        choices=Post.Types.as_user_friendly_slugs(),
        initial=Post.Types.POST.value,
        required=True,
    )
    # For events
    cost = forms.CharField(required=False)
    link = forms.CharField(required=False)
    starts = forms.DateTimeField(required=False)
    ends = forms.DateTimeField(required=False)
    phone = forms.CharField(required=False)
    email = forms.CharField(required=False)
    venue_name = forms.CharField(required=False)

    public = forms.BooleanField(initial=True, required=False)
    condition = forms.ChoiceField(
        choices=[
            ("none", _("None")),
            ("new", _("New")),
            ("used", _("Used")),
            ("needs_fixing", _("Needs Fixing")),
            ("open_box", _("Open Box")),
            ("refurbished", _("Refurbished")),
        ],
        initial=Post.ConditionType.NONE.value,
        required=False,
    )
    fixed_price = forms.BooleanField(initial=True, required=False)
    show_results = forms.BooleanField(initial=True, required=False)
    city = forms.CharField(required=False)
    sell_price = forms.FloatField(required=False)
    collection_post = forms.BooleanField(initial=False, required=False)
    project_post = forms.BooleanField(initial=False, required=False)

    duration = forms.CharField(required=False)
    meeting_password = forms.CharField(required=False)

    FIELD_NAME_MAP = {
        "title": "title",
        "body": "body",
        "state": "state",
        "category": "category",
        "state": "state",
        # 'content_type': 'content_type',
        # 'content_uid': 'content_uid',
        "rating": "rating",
        # 'pinned': 'pinned',
        "channel": "channel",
        "shareable": "shareable",
        "commentable": "commentable",
        "cost": "cost",
        "type": "type",
        "link": "link",
        "starts": "starts",
        "ends": "ends",
        "phone": "phone",
        "venue_name": "venue_name",
        "public": "public",
        "condition": "condition",
        "fixed_price": "fixed_price",
        "show_results": "show_results",
        "network": "network",
        "project": "project",
        "city": "city",
        "price_high": "sell_price",
        "collection_post": "collection_post",
        "duration": "duration",
        "meeting_password": "meeting_password",
        "project_post": "project_post",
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
        super(PostForm, self).__init__(*args, **kwargs)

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
        cleaned_data = super(PostForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)

        return cleaned_data

    def copy_values(self, post):
        """
        Iterate over all the fields and decide what to copy from where
        """
        for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
            # Copy over values from cleaned_data if present
            if cleaned_name in self.cleaned_data:
                value = self.cleaned_data[cleaned_name]
                setattr(post, field_name, value)
            # If initial is defined, reuse that value
            elif cleaned_name in self.initial:
                value = self.initial[cleaned_name]
                setattr(post, field_name, value)
            # Worst case situation, just use the default
            elif cleaned_name in self.fields:
                value = self.fields[cleaned_name].initial
                setattr(post, field_name, value)

    def clean_shareable(self):
        """Allow shareable to accept all boolean type values"""
        shareable = self.cleaned_data.get("shareable", True)
        if shareable in ["True", "true", True, 1, "1"]:
            shareable = True
        elif shareable in ["False", "false", False, 0, "0"]:
            shareable = False
        self.cleaned_data["shareable"] = shareable
        return shareable

    def clean_commentable(self):
        """Allow commentable to accept all boolean type values"""
        commentable = self.cleaned_data.get("commentable", True)
        if commentable in ["True", "true", True, 1, "1"]:
            commentable = True
        elif commentable in ["False", "false", False, 0, "0"]:
            commentable = False
        self.cleaned_data["commentable"] = commentable
        return commentable

    def clean_collection_post(self):
        """Allow collection_post to accept all boolean type values"""
        collection_post = self.cleaned_data.get("collection_post", True)
        if collection_post in ["True", "true", True, 1, "1"]:
            collection_post = True
        elif collection_post in ["False", "false", False, 0, "0"]:
            collection_post = False
        self.cleaned_data["collection_post"] = collection_post
        return collection_post

    def clean_project_post(self):
        """Allow project_post to accept all boolean type values"""
        project_post = self.cleaned_data.get("project_post", True)
        if project_post in ["True", "true", True, 1, "1"]:
            project_post = True
        elif project_post in ["False", "false", False, 0, "0"]:
            project_post = False
        self.cleaned_data["project_post"] = project_post
        return project_post

    def clean_state(self):
        """Sets the state from a slug sent by the app"""
        slug = self.cleaned_data.get("state", "")

        if slug:
            try:
                state = Post.States.from_slug(slug)
                self.cleaned_data["state"] = state
                return state
            except:
                raise forms.ValidationError(_("'%s' is not a valid state") % slug)

        return slug

    def clean_url(self):
        url = self.cleaned_data.get("url", "")
        if url:
            try:
                headers = {
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_11_5)\
                AppleWebKit/537.36 (KHTML, like Gecko) Chrome/50.0.2661.102 Safari/537.36"
                }
                requests.get(url, headers=headers)
            except:
                raise forms.ValidationError(_("'%s' is not a valid url") % url)
            # if ret.status_code != 200:
            #     raise forms.ValidationError(_("'%s' is not a valid url") % url)
        return url

    def clean_category(self):
        """Sets the state from a category sent by the app"""
        slug = self.cleaned_data.get("category", "")

        if slug:
            if Category.objects.filter(slug=slug).exists():
                category = Category.objects.get(slug=slug)
            else:
                raise forms.ValidationError(_("Invalid Category"))
            self.cleaned_data["category"] = category
            return category

        return slug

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

    def clean_project(self):
        """Sets the network from a uid sent by the app"""
        project = self.cleaned_data.get("project", None)

        if project:
            if not Project.objects.filter(uid=project).exists():
                raise forms.ValidationError(_("Invalid project"))
            else:
                project = Project.objects.get(uid=project)
                self.cleaned_data["project"] = project
                return project
        return None

    def clean_city(self):
        city = self.cleaned_data.get("city", None)

        if city:
            if not City.objects.filter(uid=city).exists():
                raise forms.ValidationError(_("Invalid city"))
            else:
                city = City.objects.get(uid=city)
                self.cleaned_data["city"] = city
                return city

    def set_point(self, post):
        latitude = self.cleaned_data.get("latitude", None)
        longitude = self.cleaned_data.get("longitude", None)

        if latitude and longitude:
            from django.contrib.gis.geos import Point

            post.point = Point(longitude, latitude)

    def save(self):

        # If there's a previous instance, reuse that
        if self.instance:
            post = self.instance
        else:
            post = Post()

        self.copy_values(post)
        self.set_point(post)
        # self.set_upload(post)
        if self.cleaned_data.get("type"):
            post.type = Post.Types.from_slug(self.cleaned_data["type"])

        if self.cleaned_data.get("condition"):
            post.condition = Post.ConditionType.from_slug(
                self.cleaned_data["condition"]
            )

        # set the price
        sell = self.cleaned_data.get("sell_price")
        if sell:
            post.price_high = Decimal(sell)
        post.fixed_price = self.cleaned_data.get("fixed_price", True)
        # if not post.body and post.title:
        #     post.body = post.title

        return post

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

        if len(images) == 1 and "," in images[0]:
            images = images[0].split(",")
        PostAttachment.objects.filter(post=instance).delete()
        instance.attachments.filter(
            type=PostAttachment.AttachmentTypes.PHOTO.value
        ).delete()
        content_type = ContentType.objects.get_for_model(instance)
        gallery, created = Gallery.objects.get_or_create(
            content_type=content_type, content_uid=instance.uid
        )

        for id in images:
            upload = Upload.objects.filter(uid=id)
            if upload.count() == 1:
                upload = Upload.objects.filter(uid=id)[0]
            else:
                if upload.filter(owner=instance.author).exists():
                    upload = upload.filter(owner=instance.author)
                if not upload:
                    return
                upload = upload[0]
            instance.upload = upload
            if not PostAttachment.objects.filter(post=instance, upload=upload).exists():
                photo = PostAttachment(post=instance, upload=upload)
                photo.type = PostAttachment.AttachmentTypes.PHOTO.value
                photo.save()
                if not GalleryItem.objects.filter(
                    gallery__content_uid=instance.content_uid,
                    image__uid=upload.uid,
                    image__owner=instance.author,
                ).exists():
                    gallery_item = GalleryItem(gallery=gallery, image=upload)
                    gallery_item.save()

    def save_url(self, instance):
        # PostAttachment.objects.filter(post=instance).delete()
        PostAttachment.objects.filter(post=instance).delete()
        if not instance.type == Post.Types.EVENT.value:
            url = self.cleaned_data.get("url")
            attachment = PostAttachment(post=instance)
            attachment.url = url
            attachment.type = PostAttachment.AttachmentTypes.URL.value
            attachment.preview = self.get_preview(url)
            attachment.save()

    def save_location(self, instance):
        location = self.cleaned_data.get("location")
        location = Location.objects.get(uid=location)
        PostAttachment.objects.filter(post=instance).delete()
        if not PostAttachment.objects.filter(post=instance, location=location).exists():
            attachment = PostAttachment(post=instance)
            attachment.location = location
            attachment.type = PostAttachment.AttachmentTypes.LOCATION.value
            attachment.save()
        else:
            attachment = PostAttachment.objects.filter(
                post=instance, location=location
            ).first()

        network = instance.network
        if (
            network
            and (not network.static_locations)
            and attachment.location not in network.locations.all()
        ):
            network.locations.add(attachment.location)
            network.save()

        # create checkin for this.
        if instance.type == Post.Types.RECOMMENDATION.value:
            ck = Checkin(location=attachment.location)
            ck.checkin_date = instance.created
            ck.network = instance.network
            ck.user = instance.author
            ck.body = instance.body
            ck.rating = instance.rating
            ck.save()

    def save_member(self, instance):
        member = self.cleaned_data.get("member")
        member = Member.objects.get(uid=member)
        PostAttachment.objects.filter(post=instance).delete()
        if (
            not instance.type == Post.Types.EVENT.value
            and not PostAttachment.objects.filter(post=instance, member=member).exists()
        ):
            attachment = PostAttachment(post=instance)
            attachment.member = member
            attachment.type = PostAttachment.AttachmentTypes.MEMBER.value
            attachment.save()

    def save_video(self, instance):
        video_uids = self.data.get("video_uids").split('|')
        PostAttachment.objects.filter(post=instance, type=PostAttachment.AttachmentTypes.VIDEO.value).delete()
        for video_uid in video_uids:
            attachment = PostAttachment(post=instance)
            attachment.video = Video.objects.filter(uid=video_uid).first()
            attachment.type = PostAttachment.AttachmentTypes.VIDEO.value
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
        PostAttachment.objects.filter(post=instance).delete()

        for id in attachments:
            upload = Upload.objects.filter(uid=id)
            if upload.exists():
                upload = Upload.objects.filter(uid=id)[0]
            else:
                if upload.filter(owner=instance.author).exists():
                    upload = upload.filter(owner=instance.author)
                upload = upload[0]
            attachment = PostAttachment(post=instance, upload=upload)
            attachment.type = PostAttachment.AttachmentTypes.from_slug(attachment_type)
            attachment.save()


class PostChangeForm(PostForm):
    title = forms.CharField(widget=forms.Textarea, required=False)
    body = forms.CharField(widget=forms.Textarea, required=False)
    # content_type = forms.CharField(widget=forms.Textarea, required=False)
    # content_uid = forms.CharField(widget=forms.Textarea, required=False)
    upload = MultipleUploadField(max_uids=10, required=False)
    body = forms.CharField(widget=forms.Textarea, required=False)
    state = forms.ChoiceField(
        choices=Post.States.as_user_friendly_slugs(),
        initial=Post.States.DRAFT.value,
        required=False,
    )

    latitude = forms.FloatField(min_value=-90.0, max_value=90.0, required=False)
    longitude = forms.FloatField(min_value=-180.0, max_value=180.0, required=False)
    rating = forms.IntegerField(initial=0, required=False, min_value=1, max_value=10)
    images = MultipleUploadField(max_uids=10, required=False)
    channel = forms.CharField(required=False)
    shareable = forms.BooleanField(initial=True, required=False)
    commentable = forms.BooleanField(initial=True, required=False)
    collection_post = forms.BooleanField(initial=False, required=False)
    duration = forms.CharField(required=False)
    meeting_password = forms.CharField(required=False)

    FIELD_NAME_MAP = {
        "title": "title",
        "body": "body",
        "state": "state",
        "type": "category",
        "state": "state",
        # 'content_type': 'content_type',
        # 'content_uid': 'content_uid',
        "rating": "rating",
        "channel": "channel",
        "shareable": "shareable",
        "commentable": "commentable",
        "collection_post": "collection_post",
        "duration": "duration",
        "meeting_password": "meeting_password",
    }

    def clean_category(self):
        """Sets the state from a category sent by the app"""
        slug = self.cleaned_data.get("category", "")

        if slug:
            if Category.objects.filter(slug=slug).exists():
                category = Category.objects.get(slug=slug)
            else:
                raise forms.ValidationError(_("Invalid Category"))
            self.cleaned_data["category"] = category
            return category

        return slug

    def clean_shareable(self):
        """Allow shareable to accept all boolean type values"""
        shareable = self.cleaned_data.get("shareable", True)
        if shareable in ["True", "true", True, 1, "1"]:
            shareable = True
        elif shareable in ["False", "false", False, 0, "0"]:
            shareable = False
        self.cleaned_data["shareable"] = shareable
        return shareable

    def clean_commentable(self):
        """Allow commentable to accept all boolean type values"""
        commentable = self.cleaned_data.get("commentable", True)
        if commentable in ["True", "true", True, 1, "1"]:
            commentable = True
        elif commentable in ["False", "false", False, 0, "0"]:
            commentable = False
        self.cleaned_data["commentable"] = commentable
        return commentable

    def clean_collection_post(self):
        """Allow collection_post to accept all boolean type values"""
        collection_post = self.cleaned_data.get("collection_post", True)
        if collection_post in ["True", "true", True, 1, "1"]:
            collection_post = True
        elif collection_post in ["False", "false", False, 0, "0"]:
            collection_post = False
        self.cleaned_data["collection_post"] = collection_post
        return collection_post

    def clean_channel(self):
        """Sets the channel from a uid sent by the app"""
        channel = self.cleaned_data.get("channel", None)

        if channel:
            if not Channel.objects.filter(uid=channel).exists():
                raise forms.ValidationError(_("Invalid Subnetwork"))
            else:
                return Channel.objects.get(uid=channel)
        return None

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

        # Delete old attachments before adding new images
        PostAttachment.objects.filter(post=instance).delete()

        content_type = ContentType.objects.get_for_model(instance)
        gallery, created = Gallery.objects.get_or_create(
            content_type=content_type, content_uid=instance.uid
        )

        for id in images:
            upload = Upload.objects.filter(uid=id)
            if upload.count() == 1:
                upload = Upload.objects.filter(uid=id)[0]
            else:
                upload = upload[0]
            photo = PostAttachment(post=instance, upload=upload)
            photo.type = PostAttachment.AttachmentTypes.PHOTO.value
            photo.save()
            if not GalleryItem.objects.filter(
                gallery__content_uid=instance.uid, image__uid=upload.uid
            ).exists():
                gallery_item = GalleryItem(gallery=gallery, image=upload)
                gallery_item.save()


class ChoiceForm(forms.Form):
    choice = forms.CharField(max_length=250, required=True)
    votes = forms.IntegerField(required=False, initial=0)
    order = forms.IntegerField(required=False, initial=0)

    FIELD_NAME_MAP = {
        "choice": "choice",
        "votes": "votes",
        "order": "order",
    }

    def _load_initial(self):
        """Extract data from the instance into a dictionary"""
        for field_name, initial_name in self.FIELD_NAME_MAP.items():
            self.initial[initial_name] = getattr(self.instance, field_name)

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop("instance", None)

        # Do the normal initialization
        super(ChoiceForm, self).__init__(*args, **kwargs)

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
        cleaned_data = super(ChoiceForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)
        return cleaned_data

    def copy_values(self, choice):
        """
        Iterate over all the fields and decide what to copy from where
        """
        for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
            # Copy over values from cleaned_data if present
            if cleaned_name in self.cleaned_data:
                value = self.cleaned_data[cleaned_name]
                setattr(choice, field_name, value)
            # If initial is defined, reuse that value
            elif cleaned_name in self.initial:
                value = self.initial[cleaned_name]
                setattr(choice, field_name, value)
            # Worst case situation, just use the default
            elif cleaned_name in self.fields:
                value = self.fields[cleaned_name].initial
                setattr(choice, field_name, value)

    def save(self):
        # If there's a previous instance, reuse that
        if self.instance:
            choice = self.instance
        else:
            choice = Choice()

        self.copy_values(choice)

        return choice


class VoteForm(forms.Form):
    choice = forms.CharField(max_length=250, required=True)

    def clean_choice(self):
        cleaned_data = super(VoteForm, self).clean()
        if "choice" in cleaned_data:
            if not Choice.objects.filter(uid=cleaned_data["choice"]).exists():
                raise forms.ValidationError(_("Invalid choice"))
        return cleaned_data

    def save(self):
        vote = Vote()
        return vote


class ChoiceChangeForm(ChoiceForm):
    choice = forms.CharField(max_length=250, required=False)
    order = forms.IntegerField(required=False, initial=0)

    FIELD_NAME_MAP = {"choice": "choice", "order": "order"}
