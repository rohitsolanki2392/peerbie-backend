from django.db.models.signals import post_delete
from folders.models import Folder, FolderContents
from generic.models import Rating, Comment, Flag, Follow, Purchase, \
    Voucher, RSVP, Like, Dislike, Share, Reminder, Welcome, \
    Request, Invite
from issues.models import Issue
from network_settings.models import Contributor, Location, Checkin, SavedLocation
from networks.models import Network, Member, ChannelMember
from payments.models import Reward
from notifications.models import InAppNotifications

def delete_content_notifications(sender, instance, **kwargs):
	"""
	delete all notification linked with the deleted object
	"""
	InAppNotifications.objects.filter(content_uid=instance.uid).delete()


post_delete.connect(delete_content_notifications,
                    sender=Folder, dispatch_uid='delete_folder_notifications')
post_delete.connect(delete_content_notifications,
                    sender=FolderContents,
                    dispatch_uid='delete_foldercontents_notifications')

post_delete.connect(delete_content_notifications,
                    sender=Rating,
                    dispatch_uid='delete_rating_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Comment,
                    dispatch_uid='delete_comment_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Flag,
                    dispatch_uid='delete_flag_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Follow,
                    dispatch_uid='delete_follow_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Purchase,
                    dispatch_uid='delete_purchases_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Voucher,
                    dispatch_uid='delete_voucher_notifications')
post_delete.connect(delete_content_notifications,
                    sender=RSVP, dispatch_uid='delete_rsvp_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Like, dispatch_uid='delete_like_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Dislike, dispatch_uid='delete_dislike_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Share, dispatch_uid='delete_share_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Reminder, dispatch_uid='delete_reminder_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Welcome, dispatch_uid='delete_welcome_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Request, dispatch_uid='delete_request_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Invite, dispatch_uid='delete_invite_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Issue, dispatch_uid='delete_issue_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Contributor,
                    dispatch_uid='delete_contributor_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Location, dispatch_uid='delete_location_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Checkin, dispatch_uid='delete_checkin_notifications')
post_delete.connect(delete_content_notifications,
                    sender=SavedLocation,
                    dispatch_uid='delete_savedlocation_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Network, dispatch_uid='delete_network_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Member, dispatch_uid='delete_member_notifications')
post_delete.connect(delete_content_notifications,
                    sender=ChannelMember,
                    dispatch_uid='delete_channelmember_notifications')
post_delete.connect(delete_content_notifications,
                    sender=Reward, dispatch_uid='delete_reward_notifications')
