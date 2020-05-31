from django.utils.translation import ugettext as _
from rest_framework import status
from rest_framework.response import Response

from api.views import BaseView
from api.exceptions import ErrorBadRequest, ErrorPermissions
from devices.tasks import send_layer_notification


class SendMessageNotification(BaseView):

    def post(self, request, username):
        if self.user.username != username:
            raise ErrorPermissions()

        conversation_id = request.POST.get('conversation', None)
        message_type = request.POST.get('type', 'text')
        message = request.POST.get('message', '')
        # print "////////\n%s/////////////" % conversation_id
        print ("--------------------------------------\n\n\n")
        print (request.POST.copy())
        # print "message_type", message_type
        # print "message", str(message)
        print ("\n\n\n--------------------------------------")
        if conversation_id is None:
            raise ErrorBadRequest(_("`conversation` needs to be send"))
        try:
            send_layer_notification(username, conversation_id, message_type, message)
        except Exception as e:
            print ("Error while sending message notifications %s" % e)
        return Response({'sucess': True}, status=status.HTTP_201_CREATED)
