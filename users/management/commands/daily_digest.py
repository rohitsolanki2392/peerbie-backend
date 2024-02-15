import collections
import logging
from optparse import make_option
from datetime import datetime, timedelta, time
from django.conf import settings

from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType

from django.db.models import Q
from django.db.models.functions import Length

from geo.models import DSTTimezone, Timezone
from posts.models import Post

# from events.models import Event
# from offers.models import Offer
from generic.models import Welcome
from users.models import ContactInformation, Profile
from networks.models import Network, Member
from users.models import DailyLog
from users.tasks import send_daily_digest_email

default_timezone_list = ["Asia/Damascus", "Europe/Istanbul", "GMT"]
DD_EMAIL_TIMEZONES = getattr(settings, "DD_EMAIL_TIMEZONES", default_timezone_list)

DEFAULT_TIME_ZONE = getattr(settings, "DEFAULT_TIME_ZONE", "America/Los_Angeles")
DAILY_DIAGET_EMAIL_TIME = getattr(settings, "DAILY_DIAGET_EMAIL_TIME", 16)
EMAIL_TIME = time(hour=DAILY_DIAGET_EMAIL_TIME, minute=0, second=0, microsecond=0)
EMAIL_TIME = datetime.combine(datetime.now(), EMAIL_TIME)

DATA_SELECTION_PERIOD = getattr(settings, "DATA_SELECTION_PERIOD", 24)

DD_CONTENT_LIMIT = getattr(settings, "DAILY_DIAGET_EMAIL_CONTENT_LIMIT", 5)

date = datetime.utcnow() + timedelta(hours=-DATA_SELECTION_PERIOD)

NETWORK_TYPES = {
    0: "School",
    1: "University",
    2: "Community",
    3: "Neighborhood",
    4: "Clubs",
    5: "Enterprise",
    6: "Public",
}

logger = logging.getLogger("commands.daily_digest")


class Command(BaseCommand):
    help = "Sending daily digest email to users"
    option_list = (
        make_option(
            "--timezone",
            action="store",
            dest="timezone",
            default=DEFAULT_TIME_ZONE,
            help="Send Daily Digest email for the a named timezone",
        ),
        make_option(
            "--user",
            action="store",
            dest="user",
            default=None,
            help="Send DD emails to specified users",
        ),
    )

    def handle(self, *args, **options):
        self.options = options

        for tz in DD_EMAIL_TIMEZONES:
            cur_time = datetime.utcnow()
            if not tz == "GMT":
                try:
                    timezone = Timezone.objects.get(name=tz)
                except Timezone.DoesNotExist:
                    raise CommandError("Timezone '%s' doesn't exist" % tz)

                if DSTTimezone.objects.filter(offset=timezone.offset).exists():
                    dstz = DSTTimezone.objects.get(offset=timezone.offset)
                    delta = timedelta(hours=float(dstz.offset + dstz.dst_offset))
                    cur_time = cur_time + delta

            if not (
                cur_time >= EMAIL_TIME and cur_time < EMAIL_TIME + timedelta(hours=1)
            ):
                continue

            logger.info(
                "Sending emails for [%s]",
                str(tz),
            )

            if not tz == "GMT":
                users = (
                    User.objects.filter(profile__city__timezone=timezone)
                    .filter(email__isnull=False, profile__isnull=False)
                    .exclude(email="")
                )
            else:
                users = (
                    User.objects.filter(profile__city__timezone__isnull=True)
                    .filter(email__isnull=False, profile__isnull=False)
                    .exclude(email="")
                )

            if self.options.get("user"):
                users = users.filter(email__in=self.options["user"].split(","))

            # Restricted to Peerbie now. Remove this line
            users = User.objects.filter(
                network_member__network_id="f1f72d60-33d7-448d-b3a0-8df514895727",
                id__in=[643, 249, 254, 234, 642, 1051, 394, 3455],
            )
            self.send_email(users)
            self.send_network_dd_email(tz, timezone)

            # Removing old logsdaily_digest
            DailyLog.objects.filter(date__lt=datetime.now().date()).delete()

    def send_network_dd_email(self, tz, timezone):
        logger.info("Sending managed network emails")
        # for network in Network.objects.filter((Q(ios_app_url__isnull=False) & ~Q(ios_app_url='')) |
        #                                     (Q(and_app_url__isnull=False) & ~Q(and_app_url='')) |
        #                                     (Q(contributor__isnull=False) & ~Q(contributor=''))).\
        #    order_by('network_type'):

        # Restricted to Peerbie now. Remove this line and uncomment above.
        for network in Network.objects.filter(
            uid="f1f72d60-33d7-448d-b3a0-8df514895727"
        ):
            members = (
                Member.objects.filter(network=network, state=Member.States.Active.value)
                .filter(user__email__isnull=False, user__profile__isnull=False)
                .exclude(user__email="")
            )

            # Uncomment this
            members = members.filter(
                pk__in=[
                    "4a31bcc506e142fd89e01ed8bad83aa2",
                    "0d7d7fe5ef7b4fb9842f79cd90c2b002",
                    "ea694de99f714b878f5f5393d00aa988",
                    "cbaa051b24b147e1b2c859bc0da6c60f",
                    "b9cbd2f1bc524cbdbd74e8e0a55ae8eb",
                    "3bc7cf686e7647f59fe9c7e26bd74310",
                    "77598a3773ee4e58bd922bf9453ceed8",
                    "4e04b2c1167842be8dc35153b0d62708",
                ]
            )
            # if not tz == 'GMT':
            #     members = members.filter(user__profile__city__timezone=timezone)
            # else:
            #     members = members.filter(user__profile__city__timezone__isnull=True)

            if self.options.get("user"):
                members = members.filter(
                    user__email__in=self.options["user"].split(",")
                )

            for member in members:
                if not DailyLog.objects.filter(
                    user=member.user, network=member.network, date=datetime.now().date()
                ).exists():
                    user = member.user
                    d = collections.OrderedDict()
                    profile = Profile.objects.get(user=member.user)
                    network = member.network
                    if not profile.has_enabled_dd(network):
                        continue
                    network_name = NETWORK_TYPES[network.network_type]
                    email_data = {"network": network, "type": network_name}
                    d = {}
                    members_count = network.member_networks.filter(
                        state=Member.States.Active.value, joined__gte=date
                    ).count()
                    if members_count:
                        d.update({"members": (members_count, None)})

                    welcome_count = Welcome.objects.filter(
                        content_type=ContentType.objects.get_for_model(Network),
                        content_uid=network.uid,
                        created__gte=date,
                    ).count()
                    if welcome_count:
                        d.update({"welcomes": (welcome_count, None)})

                    post_count = (
                        Post.objects.filter(
                            state=Post.States.ACTIVE, network=network, created__gte=date
                        )
                        .filter(Q(related_id__isnull=True) | Q(related_id=""))
                        .filter(
                            Q(content_privacy={}, custom_privacy__isnull=True)
                            | Q(
                                content_privacy__isnull=True,
                                custom_privacy__isnull=True,
                            )
                            | member.content_privacy_conditions
                            | Q(custom_privacy__icontains=user.id)
                        )
                        .exclude(type=Post.Types.RECOMMENDATION.value)
                        .annotate(title_len=Length("title"), body_len=Length("body"))
                        .filter(title_len__gte=2, body_len__gt=8)
                        .count()
                    )
                    if post_count:
                        posts = (
                            Post.objects.filter(
                                state=Post.States.ACTIVE.value,
                                network=network,
                                created__gte=date,
                            )
                            .filter(Q(related_id__isnull=True) | Q(related_id=""))
                            .filter(
                                Q(content_privacy={}, custom_privacy__isnull=True)
                                | Q(
                                    content_privacy__isnull=True,
                                    custom_privacy__isnull=True,
                                )
                                | member.content_privacy_conditions
                                | Q(custom_privacy__icontains=user.id)
                            )
                            .exclude(type=Post.Types.RECOMMENDATION.value)
                            .annotate(
                                title_len=Length("title"), body_len=Length("body")
                            )
                            .filter(title_len__gte=2, body_len__gt=8)[:DD_CONTENT_LIMIT]
                        )
                        d.update({"posts": (post_count, posts)})

                    recommentation_count = (
                        Post.objects.filter(
                            state=Post.States.ACTIVE, network=network, created__gte=date
                        )
                        .filter(Q(related_id__isnull=True) | Q(related_id=""))
                        .filter(
                            Q(content_privacy={}, custom_privacy__isnull=True)
                            | Q(
                                content_privacy__isnull=True,
                                custom_privacy__isnull=True,
                            )
                            | member.content_privacy_conditions
                            | Q(custom_privacy__icontains=user.id)
                        )
                        .filter(type=Post.Types.RECOMMENDATION.value)
                        .annotate(title_len=Length("title"), body_len=Length("body"))
                        .filter(title_len__gte=2, body_len__gt=8)
                        .count()
                    )
                    if recommentation_count:
                        recommentations = (
                            Post.objects.filter(
                                state=Post.States.ACTIVE.value,
                                network=network,
                                created__gte=date,
                            )
                            .filter(Q(related_id__isnull=True) | Q(related_id=""))
                            .filter(
                                Q(content_privacy={}, custom_privacy__isnull=True)
                                | Q(
                                    content_privacy__isnull=True,
                                    custom_privacy__isnull=True,
                                )
                                | member.content_privacy_conditions
                                | Q(custom_privacy__icontains=user.id)
                            )
                            .filter(type=Post.Types.RECOMMENDATION.value)
                            .annotate(
                                title_len=Length("title"), body_len=Length("body")
                            )
                            .filter(title_len__gte=2, body_len__gt=8)[:DD_CONTENT_LIMIT]
                        )
                        d.update(
                            {"recommentations": (recommentation_count, recommentations)}
                        )

                    if any(d.values()):
                        email_data.update(d)
                        context = {
                            "user_data": email_data,
                        }

                        logger.info(
                            "Sending %s emails for [%s]",
                            network.name,
                            str(user.username),
                        )
                        send_daily_digest_email.delay(context, user.email, True)

    def send_email(self, users):
        for user in User.objects.filter(id__in=users):
            if not DailyLog.objects.filter(
                user=user, network__isnull=True, date=datetime.now().date()
            ).exists():
                profile = Profile.objects.get(user=user)
                user_data = collections.OrderedDict()
                user_data = self.get_basic_data(profile, user_data)
                for m in (
                    user.network_member.filter(state=Member.States.Active.value)
                    .exclude(
                        (
                            Q(network__ios_app_url__isnull=False)
                            & ~Q(network__ios_app_url="")
                        )
                        | ~Q(network__contributor=None)
                    )
                    .order_by("network__network_type")
                ):
                    has_content = True
                    network = m.network
                    if not profile.has_enabled_dd(network):
                        continue
                    network_name = NETWORK_TYPES[network.network_type]
                    if network_name not in user_data:
                        user_data[network_name] = []

                    d = {network: {}}

                    members_count = network.member_networks.filter(
                        joined__gte=date
                    ).count()
                    if members_count:
                        d[network].update({"members": (members_count, None)})

                    welcome_count = Welcome.objects.filter(
                        content_type=ContentType.objects.get_for_model(Network),
                        content_uid=network.uid,
                        created__gte=date,
                    ).count()
                    if welcome_count:
                        d[network].update({"welcomes": (welcome_count, None)})

                    post_count = (
                        Post.objects.filter(
                            state=Post.States.ACTIVE.value,
                            network=network,
                            created__gte=date,
                        )
                        .filter(Q(related_id__isnull=True) | Q(related_id=""))
                        .filter(
                            Q(content_privacy={}, custom_privacy__isnull=True)
                            | Q(
                                content_privacy__isnull=True,
                                custom_privacy__isnull=True,
                            )
                            | m.content_privacy_conditions
                            | Q(custom_privacy__icontains=user.id)
                        )
                        .annotate(title_len=Length("title"), body_len=Length("body"))
                        .filter(title_len__gte=2, body_len__gt=8)
                        .exclude(type=Post.Types.RECOMMENDATION.value)
                        .count()
                    )
                    if post_count:
                        posts = (
                            Post.objects.filter(
                                state=Post.States.ACTIVE.value,
                                network=network,
                                created__gte=date,
                            )
                            .filter(Q(related_id__isnull=True) | Q(related_id=""))
                            .filter(
                                Q(content_privacy={}, custom_privacy__isnull=True)
                                | Q(
                                    content_privacy__isnull=True,
                                    custom_privacy__isnull=True,
                                )
                                | m.content_privacy_conditions
                                | Q(custom_privacy__icontains=user.id)
                            )
                            .annotate(
                                title_len=Length("title"), body_len=Length("body")
                            )
                            .filter(title_len__gte=2, body_len__gt=8)
                            .exclude(type=Post.Types.RECOMMENDATION.value)[
                                :DD_CONTENT_LIMIT
                            ]
                        )
                        d[network].update({"posts": (post_count, posts)})

                    recommentation_count = (
                        Post.objects.filter(
                            state=Post.States.ACTIVE.value,
                            network=network,
                            created__gte=date,
                        )
                        .filter(Q(related_id__isnull=True) | Q(related_id=""))
                        .filter(
                            Q(content_privacy={}, custom_privacy__isnull=True)
                            | Q(
                                content_privacy__isnull=True,
                                custom_privacy__isnull=True,
                            )
                            | m.content_privacy_conditions
                            | Q(custom_privacy__icontains=user.id)
                        )
                        .filter(type=Post.Types.RECOMMENDATION.value)
                        .annotate(title_len=Length("title"), body_len=Length("body"))
                        .filter(title_len__gte=2, body_len__gt=8)
                        .count()
                    )
                    if recommentation_count:
                        recommentations = (
                            Post.objects.filter(
                                state=Post.States.ACTIVE.value,
                                network=network,
                                created__gte=date,
                            )
                            .filter(Q(related_id__isnull=True) | Q(related_id=""))
                            .filter(
                                Q(content_privacy={}, custom_privacy__isnull=True)
                                | Q(
                                    content_privacy__isnull=True,
                                    custom_privacy__isnull=True,
                                )
                                | m.content_privacy_conditions
                                | Q(custom_privacy__icontains=user.id)
                            )
                            .filter(type=Post.Types.RECOMMENDATION.value)
                            .annotate(
                                title_len=Length("title"), body_len=Length("body")
                            )
                            .filter(title_len__gte=2, body_len__gt=8)[:DD_CONTENT_LIMIT]
                        )
                        d[network].update(
                            {"recommentations": (recommentation_count, recommentations)}
                        )

                    if any(d.values()):
                        user_data[network_name].append(d)
                    else:
                        has_content = False

                    if (not user_data[network_name]) or not has_content:
                        del user_data[network_name]

                if user_data:
                    context = {
                        "user_data": user_data,
                    }

                    logger.info("Sending emails for [%s]", str(user.username))
                    send_daily_digest_email.delay(context, user.email)

    def get_basic_data(self, profile, user_data):
        has_content = True
        user = profile.user
        contact_info = ContactInformation.objects.filter(imported_users=user)
        user_data["Friends & Family"] = [{"contactinfo": {}}]
        members_count = Profile.objects.filter(
            contact__in=contact_info, user__date_joined__gte=date
        ).count()
        if members_count:
            members = Profile.objects.filter(
                contact__in=contact_info, user__date_joined__gte=date
            )
            user_data["Friends & Family"][0]["contactinfo"]["members"] = (
                members_count,
                members,
            )

        welcome_count = Welcome.objects.filter(
            content_type=ContentType.objects.get_for_model(ContactInformation),
            content_uid=profile.contact.uid,
            created__gte=date,
        ).count()
        if welcome_count:
            welcomes = Welcome.objects.filter(
                content_type=ContentType.objects.get_for_model(ContactInformation),
                content_uid=profile.contact.uid,
                created__gte=date,
            )
            user_data["Friends & Family"][0]["contactinfo"]["welcomes"] = (
                welcome_count,
                welcomes,
            )

        post_count = (
            Post.objects.filter(
                state=Post.States.ACTIVE.value,
                custom_privacy__icontains=user.id,
                created__gte=date,
            )
            .filter(Q(related_id__isnull=True) | Q(related_id=""))
            .filter(content_type=ContentType.objects.get_for_model(ContactInformation))
            .annotate(title_len=Length("title"), body_len=Length("body"))
            .filter(title_len__gte=2, body_len__gt=5)
            .exclude(type=Post.Types.RECOMMENDATION.value)
            .count()
        )

        if post_count:
            posts = (
                Post.objects.filter(
                    state=Post.States.ACTIVE.value,
                    custom_privacy__icontains=user.id,
                    created__gte=date,
                )
                .filter(Q(related_id__isnull=True) | Q(related_id=""))
                .filter(
                    content_type=ContentType.objects.get_for_model(ContactInformation)
                )
                .annotate(title_len=Length("title"), body_len=Length("body"))
                .filter(title_len__gte=2, body_len__gt=5)
                .exclude(type=Post.Types.RECOMMENDATION.value)[:DD_CONTENT_LIMIT]
            )
            user_data["Friends & Family"][0]["contactinfo"]["posts"] = post_count, posts

        recommentation_count = (
            Post.objects.filter(
                state=Post.States.ACTIVE.value,
                custom_privacy__icontains=user.id,
                created__gte=date,
            )
            .filter(Q(related_id__isnull=True) | Q(related_id=""))
            .filter(content_type=ContentType.objects.get_for_model(ContactInformation))
            .annotate(title_len=Length("title"), body_len=Length("body"))
            .filter(type=Post.Types.RECOMMENDATION.value)
            .filter(title_len__gte=2, body_len__gt=5)
            .count()
        )
        if recommentation_count:
            recommentations = (
                Post.objects.filter(
                    state=Post.States.ACTIVE.value,
                    custom_privacy__icontains=user.id,
                    created__gte=date,
                )
                .filter(Q(related_id__isnull=True) | Q(related_id=""))
                .filter(
                    content_type=ContentType.objects.get_for_model(ContactInformation)
                )
                .annotate(title_len=Length("title"), body_len=Length("body"))
                .filter(type=Post.Types.RECOMMENDATION.value)
                .filter(title_len__gte=2, body_len__gt=5)[:DD_CONTENT_LIMIT]
            )
            user_data["Friends & Family"][0]["contactinfo"]["recommentations"] = (
                recommentation_count,
                recommentations,
            )

        if not any(user_data["Friends & Family"][0]["contactinfo"].values()):
            has_content = False

        if not has_content:
            del user_data["Friends & Family"]

        return user_data
