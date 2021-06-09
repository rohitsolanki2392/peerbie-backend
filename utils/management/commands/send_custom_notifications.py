import datetime
from django.db.models.functions import Now
from django.core.management.base import BaseCommand

from utils.helpers import validate_assign_reward
from utils.sql_helpers import ConvertToTimezone
# from utils.helpers import get_privacy_filtered_results
from users.models import Profile
from networks.models import Member, UserActivityLog
# from folders.models import ToDoList
from issues.models import ToDo
from notifications.models import InAppNotifications, InAppNotificationType


class Command(BaseCommand):

    def handle(self, *args, **kwargs):
        """Handle that runs management command."""

        for profile in Profile.objects.exclude(timezone__isnull=True).annotate(
                local_time=ConvertToTimezone(Now(), 'timezone')).filter(
                local_time__hour__gte=9).select_related('user').distinct():
            user = profile.user
            for member in Member.objects.filter(
                    user=user, network__network_type=5).exclude(
                    member_role__role__slug='external').select_related('network'):
                if member.network and member.network.week_days \
                        and datetime.date.today().weekday() not in member.network.week_days:
                    continue
                start_day = UserActivityLog.objects.filter(
                    user=user, network=member.network, start_time__date=profile.local_time.date()).exists()
                if ToDo.objects.filter(user=user, network=member.network, status=ToDo.Status.OPEN.value).exists() \
                        and not start_day:
                    inappnotification_type = InAppNotificationType.objects.get(slug='forgot-start-day')
                    if not InAppNotifications.objects.filter(
                            inappnotification_type=inappnotification_type,
                            user=user, created__date=profile.local_time.date(),
                            network=member.network).exists():
                        msg = InAppNotifications(
                            custom_privacy=[user.id],
                            inappnotification_type=inappnotification_type, content=member,
                            user=user, network=member.network)
                        msg.save()
                    print ('Have you forgotten to take "Start-Day" action?')
                else:
                    # todolists = ToDoList.objects.filter(network=member.network)
                    # todolists = get_privacy_filtered_results(member, todolists, member.user)
                    # if todolists:
                    inappnotification_type = InAppNotificationType.objects.get(slug='create-todo-tasks')
                    if not InAppNotifications.objects.filter(
                            inappnotification_type=inappnotification_type,
                            user=user, created__date=profile.local_time.date(),
                            network=member.network).exists():
                        msg = InAppNotifications(
                            custom_privacy=[user.id],
                            inappnotification_type=inappnotification_type, content=member, user=user,
                            network=member.network)
                        msg.save()
                    print ("It's time to add some to-do tasks and get productive!")
            # profile.save()

        for profile in Profile.objects.exclude(timezone__isnull=True).annotate(
                local_time=ConvertToTimezone(Now(), 'timezone')).filter(
                local_time__hour__gte=19).select_related('user').distinct():
            user = profile.user
            for member in Member.objects.filter(
                    user=user, network__network_type=5).exclude(
                    member_role__role__slug='external').select_related('network'):
                if member.network and member.network.week_days \
                        and datetime.date.today().weekday() not in member.network.week_days:
                    continue
                start_day = UserActivityLog.objects.filter(
                    user=user, network=member.network, start_time__date=profile.local_time.date()).exists()
                end_day = UserActivityLog.objects.filter(
                    user=user, network=member.network,
                    start_time__date=profile.local_time.date(), end_time__isnull=False).exists()
                if start_day and not end_day:
                    inappnotification_type = InAppNotificationType.objects.get(slug='forgot-end-day')
                    if not InAppNotifications.objects.filter(
                            inappnotification_type=inappnotification_type,
                            user=user, created__date=profile.local_time.date(),
                            network=member.network).exists():
                        msg = InAppNotifications(
                            custom_privacy=[user.id],
                            inappnotification_type=inappnotification_type, content=member, user=user,
                            network=member.network)
                        msg.save()
                    print ('Have you forgotten to take "End-Day" action?')
            # profile.save()

        for profile in Profile.objects.exclude(timezone__isnull=True).annotate(
                local_time=ConvertToTimezone(Now(), 'timezone')).filter(
                local_time__hour__gte=17).select_related('user').distinct():
            user = profile.user
            for member in Member.objects.filter(
                    user=user, network__network_type=5).exclude(
                    member_role__role__slug='external').select_related('network'):
                if member.network and member.network.week_days \
                        and datetime.date.today().weekday() not in member.network.week_days:
                    continue
                start_day = UserActivityLog.objects.filter(
                    user=user, network=member.network, start_time__date=profile.local_time.date()).exists()
                if start_day:
                    if not ToDo.objects.filter(user=user, network=member.network,
                                               closed_date__date=datetime.datetime.now().date()).exists():
                        inappnotification_type = InAppNotificationType.objects.get(slug='pending-tasks-complete')
                        if not InAppNotifications.objects.filter(
                                inappnotification_type=inappnotification_type,
                                user=user, created__date=profile.local_time.date(),
                                network=member.network).exists():
                            msg = InAppNotifications(
                                custom_privacy=[user.id],
                                inappnotification_type=inappnotification_type, content=member, user=user,
                                network=member.network)
                            msg.save()
                        print ('You have pending tasks to complete today')
                    elif ToDo.objects.filter(user=user, network=member.network,
                                             closed_date__date=datetime.datetime.now().date()).exists():
                        inappnotification_type = InAppNotificationType.objects.get(slug='congrats-end-day')
                        if not InAppNotifications.objects.filter(
                                inappnotification_type=inappnotification_type,
                                user=user, created__date=profile.local_time.date(),
                                network=member.network).exists():
                            msg = InAppNotifications(
                                custom_privacy=[user.id],
                                inappnotification_type=inappnotification_type, content=member, user=user,
                                network=member.network)
                            msg.save()
                        validate_assign_reward.delay(instance_id=member.uid, instance_type='Member',
                                                     slug='congrats-end-day',
                                                     member_id=member.uid, user_id=user.id,
                                                     network_id=member.network.uid)
                        print ("Good Job! You've achieved plenty today :)")
            # profile.save()
