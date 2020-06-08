import logging
from django.db.models import Q

from django.core.management.base import NoArgsCommand
from django.contrib.auth.models import User, Group
from users.models import ContactInformation, Profile
from payments.models import Reward

logger = logging.getLogger('commands.utils_signup_correction')


class Command(NoArgsCommand):
    help = "Complete user signups which only created auth_user records"

    def handle_noargs(self, **options):
        users = User.objects.filter(profile__isnull=True)
        for user in users:
            # profile creation
            if ContactInformation.objects.filter(Q(user_contact__user__isnull=True),
                                                 Q(email=user.username) |
                                                 Q(phone1=user.username) |
                                                 Q(email=user.email)).exists():
                contact = ContactInformation.objects.filter(Q(user_contact__user__isnull=True),
                                                            Q(email=user.username) |
                                                            Q(phone1=user.username) |
                                                            Q(email=user.email))[0]
            else:
                contact = ContactInformation()
                contact.save()
            profile = Profile(user=user, contact=contact)
            profile.save()
            logger.info('Profile created for user %s', str(user.username))
            # Credit Assigining
            if not user.reward_set.count():
                Reward.assign_to_user(user)
                logger.info('Signup credit assigned for user %s', str(user.username))
            # Adding Group
            if not user.groups.count():
                group = Group.objects.get(name='Users')
                user.groups.add(group)
                logger.info('User group added for user %s', str(user.username))
