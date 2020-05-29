# from __future__ import absolute_import
# import sys
# import os
# # from decimal import Decimal
# from bs4 import BeautifulSoup

# from django.conf import settings
# from django.utils import translation
# from django.utils.translation import ugettext as _
# from posts.models import Post
# from .base import NotificationServiceBase, NotificationServiceError

# from apns import APNs, Payload
# from circles.models import Circle

# DEVICES_APNSCERT_PATH = getattr(settings, 'DEVICES_APNSCERT_PATH', '/etc/ssl/apns-cert.pem')
# URL_SCHEMA = "%(intent)s/%(data)s"


# class APNS(NotificationServiceBase):
#     """
#     APNS-based notification service.
#     """

#     def __init__(self, *args, **kwargs):
#         """Initialize the notification service"""

#         self._circle = None
#         self.user = None

#         self.apns = APNs(use_sandbox=settings.DEBUG, cert_file=DEVICES_APNSCERT_PATH)
#         circle = kwargs.pop('circle', None)
#         device = kwargs.pop('device')
#         if circle:
#             if isinstance(circle, str):
#                 circle = str(circle)
#             elif isinstance(circle, Circle):
#                 circle = str(circle.uid)
#             self._circle = circle
#             if os.path.isdir('/etc/ssl/%s/' % circle):
#                 self.apns = APNs(use_sandbox=settings.DEBUG, cert_file='/etc/ssl/%s/apns-cert.pem' % circle)
#             else:
#                 if self.circle:
#                     if self.circle.get_sub_type and os.path.isdir('/etc/ssl/%s/' % self.circle.get_sub_type.lower()):
#                         self.apns = APNs(use_sandbox=settings.DEBUG, cert_file='/etc/ssl/%s/apns-cert.pem' % self.circle.get_sub_type.lower())
#                     elif os.path.isdir('/etc/ssl/%s/' % self.circle.get_circle_type):
#                         self.apns = APNs(use_sandbox=settings.DEBUG, cert_file='/etc/ssl/%s/apns-cert.pem' % self.circle.get_circle_type)

#         super(APNS, self).__init__(device, *args, **kwargs)

#     @property
#     def circle(self):
#         return Circle.objects.get(uid=self._circle) if self._circle else None

#     # def prepare_offer_payload(self, offer):
#     #     """Prepare payload for an offer"""

#     #     # Prepare extra data
#     #     dsp = {
#     #         'nav': URL_SCHEMA % {'intent': 'offers', 'data': str(offer.uid)},
#     #     }
#     #     if offer.type == offer.Types.FLASH_DEAL:
#     #         dsp['t'] = 2

#     #     return Payload(alert=offer.notification_title, sound="default",
#     #                    category="FFEACTION", content_available="1", custom={'dsp': dsp})

#     # def prepare_event_payload(self, event):
#     #     """Sends an event to the device"""

#     #     url = URL_SCHEMA % {'intent': 'events', 'data': str(event.uid)}
#     #     return Payload(alert=event.name, sound="default", category="OTHER",
#     #                    content_available="1", custom={'dsp': {'nav': url, 't': 3}})

#     # def prepare_url_payload(self, title='', description='', url=''):
#     #     """Prepare payload for an URL notification"""

#     #     nav = URL_SCHEMA % {'intent': 'notification', 'data': 'loadUrl'}
#     #     text = _(title)
#     #     custom = {
#     #         'dsp': {
#     #             'nav': nav,
#     #             'act': url,
#     #             'msgButton': _('Claim'),
#     #             't': 5
#     #         }
#     #     }

#     #     return Payload(alert=text, sound="default", category="OTHER", content_available="1", custom=custom)

#     def prepare_send_ondemand_notification(self, ondemand_notification, user=None):
#         "Prepares payload for an on demand notification"

#         self.user = user
#         # Prepare extra data
#         dsp = {'nav': ondemand_notification.url, 't': 6}

#         return Payload(alert={'title': ondemand_notification.title, 'body': ondemand_notification.body}, sound="default", category="other",
#                        content_available="1", custom={'dsp': dsp}, badge=self.device.badge_count + 1)

#     def do_send_notification(self, payload, receipt=None):
#         """Do the actual sending"""
#         from devices.models import NotificationReceipt
#         if self.user and self.user == self.device.user:
#             return False
#         print "///////////////////", payload
#         try:
#             self.apns.gateway_server.send_notification(self.device.token, payload)
#             self.device.badge_count += 1
#             self.device.save()
#         except Exception, e:
#             if receipt:
#                 if NotificationReceipt.objects.filter(id=receipt.id).exists():
#                     NotificationReceipt.objects.filter(id=receipt.id).delete()
#             raise NotificationServiceError("APNS: %s" % e.message)
#         return True

#     def prepare_notification_payload(self, content):
#         """Prepare payload for an offer purchase"""

#         self.user = content.user

#         try:
#             locale = self.device.user.profile.get_default_locale
#             translation.activate(locale)
#         except Exception, e:
#             print 'Locale Exception-----------', e

#         text = _(BeautifulSoup(content.generate_body()).text)
#         title = self.circle.formatted_name if self.circle else "Contacts"
#         if self.circle:
#             intent = "circles/%s" % str(self.circle.uid)
#         else:
#             intent = "contacts/"
#         intent = intent + content.follow_url
#         intent = intent.replace('//', '/')
#         if len(intent) > 75:
#             data = ''
#         else:
#             data = str(content.uid)
#         custom = {'dsp': {'nav': URL_SCHEMA % {'intent': intent, 'data': data},
#                           'circle_id': self._circle}}
#         if getattr(content, 'content', None):
#             custom['dsp']['contentType'] = content.content.__class__.__name__
#             custom['dsp']['contentUid'] = str(content.content.uid)
#             if content.content.__class__.__name__ == 'Comment':
#                 if getattr(content.content, 'content', None) and isinstance(content.content.content, Post):
#                     custom['dsp']['contentType'] = 'Post'
#                     custom['dsp']['contentUid'] = str(content.content.content_uid)

#         return Payload(alert={'title': title, 'body': text}, sound="default", category="other",
#                        content_available="1", custom=custom, badge=self.device.badge_count + 1)

#     def prepare_send_layer_notification(self, data):
#         """Prepare payload for an offer purchase"""

#         self.user = data.get('sender')

#         title = self.circle.formatted_name if self.circle else "Contacts"
#         if data['message']:
#             body = '%s: %s' % (data['username'], data['message'])
#         else:
#             body = '%s sent you a %s' % (data['username'], data['message_type'])
#         if self.circle:
#             intent = "circles/%s" % str(self.circle.uid)
#         else:
#             intent = "contacts/"
#         intent = intent + data['conversation_id']
#         intent = intent.replace('//', '/')

#         custom = {'dsp': {'nav': URL_SCHEMA % {'intent': intent, 'data': str(data['conversation_id'])},
#                           'metadata': data['metadata'],
#                           'circle_id': self._circle,
#                           'conversation_id': str(data['conversation_id']),
#                           'username': data['conversation_name'] or data['username']}}

#         return Payload(alert={'title': title, 'body': body}, sound="default", category="message",
#                        content_available="1", custom=custom, badge=self.device.badge_count + 1)

#     def update_payload(self, payload, content, receipt):
#         "updating payload"
#         title = payload.dict()['aps']['alert']
#         payload.alert = title
#         payload.dict()['dsp']['r'] = receipt.id
#         if (sys.getsizeof(payload) > 255):
#             try:
#                 title = title.split('at')
#                 del title[-1]
#                 title = "".join(title)
#             except:
#                 pass
#         payload.alert = title
#         return payload
