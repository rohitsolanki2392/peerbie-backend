
import json
import time

import requests


class FCMError(Exception):
    """
    PyFCM Error
    """
    pass


class AuthenticationError(FCMError):
    """
    API key not found or there was an error authenticating the sender
    """
    pass


class FCMServerError(FCMError):
    """
    Internal server error or timeout error on Firebase cloud messaging server
    """
    pass


class InvalidDataError(FCMError):
    """
    Invalid input
    """
    pass


class InternalPackageError(FCMError):
    """
    JSON parsing error, please create a new github issue describing what you're doing
    """
    pass


class FCMNotification(object):

    CONTENT_TYPE = "application/json"
    FCM_END_POINT = "https://fcm.googleapis.com/fcm/send"
    # FCM only allows up to 1000 reg ids per bulk message.
    FCM_MAX_RECIPIENTS = 1000

    FCM_HIGH_PRIORITY = 'high'

    def __init__(self, api_key=None, proxy_dict=None, env=None, json_encoder=None):
        """
        :type proxy_dict: dict, api_key: string
        """
        if api_key:
            self._FCM_API_KEY = api_key
        else:
            raise AuthenticationError("Please provide the api_key in the google-services.json file")
        self.FCM_REQ_PROXIES = None
        self.send_request_responses = list()

        self.json_encoder = json_encoder

    def request_headers(self):
        return {
            "Content-Type": self.CONTENT_TYPE,
            "Authorization": "key=" + self._FCM_API_KEY,
        }

    def json_dumps(self, data):
        """Standardized json.dumps function with separators and sorted keys set."""
        # return (json.dumps(data, separators=(',', ':'), sort_keys=True, cls=self.json_encoder)
        #         .encode('utf8'))

        return json.dumps(
            data,
            separators=(',', ':'),
            sort_keys=True,
            cls=self.json_encoder,
            ensure_ascii=False
        ).encode('utf8')

    def parse_payload(self,
                      registration_ids=None,
                      topic_name=None,
                      message_body=None,
                      message_title=None,
                      message_icon=None,
                      sound=None,
                      condition=None,
                      collapse_key=None,
                      delay_while_idle=False,
                      time_to_live=None,
                      restricted_package_name=None,
                      low_priority=False,
                      dry_run=False,
                      data_message=None,
                      click_action=None,
                      badge=None,
                      color=None,
                      tag=None,
                      body_loc_key=None,
                      body_loc_args=None,
                      title_loc_key=None,
                      title_loc_args=None,
                      content_available=None,
                      mutable_content=None,
                      remove_notification=False,
                      extra_notification_kwargs={},
                      os_type=0,
                      **extra_kwargs):

        """
        :rtype: json
        """
        fcm_payload = dict()
        if registration_ids:
            if len(registration_ids) > 1:
                fcm_payload['registration_ids'] = registration_ids
            else:
                fcm_payload['to'] = registration_ids[0]
        if condition:
            fcm_payload['condition'] = condition
        else:
            # In the `to` reference at: https://firebase.google.com/docs/cloud-messaging/http-server-ref#send-downstream
            # We have `Do not set this field (to) when sending to multiple topics`
            # Which is why it's in the `else` block since `condition` is used when multiple topics are being targeted
            if topic_name:
                fcm_payload['to'] = '/topics/%s' % topic_name
        # Add a object within the payload to set priority of the messages with reference to
        # https://firebase.google.com/docs/cloud-messaging/concept-options#setting-the-priority-of-a-message
        # required for legacy http otherwise data messages with priority as high are sent with normal priority
        if os_type == 0:
            fcm_payload['android'] = dict(priority=self.FCM_HIGH_PRIORITY)
            click_action = 'SplashActivity'
            # fcm_payload['notification'] = {
            #     'title': message_title,
            #     'body': message_body, 'badge': None,
            #     'click_action': 'SplashActivity'
            # }
            # added notification as per sudhan's request
        elif os_type in [1, 2]:
            fcm_payload['notification'] = {
                'title': message_title,
                'sound': 'default',
                'body': message_body, 'badge': None,
                'click_action': data_message['data'].get('category', None) if 'data' in data_message else None
            }

        else:
            # Do something for web here.
            pass

        if delay_while_idle:
            fcm_payload['delay_while_idle'] = delay_while_idle
        if collapse_key:
            fcm_payload['collapse_key'] = collapse_key
        if time_to_live:
            if isinstance(time_to_live, int):
                fcm_payload['time_to_live'] = time_to_live
            else:
                raise InvalidDataError("Provided time_to_live is not an integer")
        if restricted_package_name:
            fcm_payload['restricted_package_name'] = restricted_package_name
        if dry_run:
            fcm_payload['dry_run'] = dry_run

        if data_message:
            if isinstance(data_message, dict):
                if 'data' in data_message:
                    tmp_data = data_message.pop('data')
                    for i in tmp_data:
                        data_message[i] = tmp_data[i]
                fcm_payload['data'] = data_message
            else:
                raise InvalidDataError("Provided data_message is in the wrong format")
        fcm_payload['data']['e'] = 0
        if message_icon:
            fcm_payload['data']['icon'] = message_icon
        # If body is present, use it
        if message_body:
            fcm_payload['data']['body'] = message_body
        # Else use body_loc_key and body_loc_args for body
        else:
            if body_loc_key:
                fcm_payload['data']['body_loc_key'] = body_loc_key
            if body_loc_args:
                if isinstance(body_loc_args, list):
                    fcm_payload['data']['body_loc_args'] = body_loc_args
                else:
                    raise InvalidDataError('body_loc_args should be an array')
        # If title is present, use it
        if message_title:
            fcm_payload['data']['title'] = message_title
        # Else use title_loc_key and title_loc_args for title
        else:
            if title_loc_key:
                fcm_payload['data']['title_loc_key'] = title_loc_key
            if title_loc_args:
                if isinstance(title_loc_args, list):
                    fcm_payload['data']['title_loc_args'] = title_loc_args
                else:
                    raise InvalidDataError('title_loc_args should be an array')

        # This is needed for iOS when we are sending only custom data messages
        if content_available and isinstance(content_available, bool):
            fcm_payload['content_available'] = content_available

        # This is needed for iOS when we are sending rich notifications for iOS 10+
        # https://firebase.google.com/docs/cloud-messaging/http-server-ref#downstream-http-messages-json
        if mutable_content and isinstance(mutable_content, bool):
            fcm_payload['mutable_content'] = mutable_content

        if click_action:
            fcm_payload['data']['click_action'] = click_action
        if isinstance(badge, int) and badge >= 0:
            if 'notification' in fcm_payload:
                fcm_payload['notification']['badge'] = badge
            else:
                fcm_payload['data']['badge'] = badge
        if color:
            fcm_payload['data']['color'] = color
        if tag:
            fcm_payload['data']['tag'] = tag
        # only add the 'sound' key if sound is not None
        # otherwise a default sound will play -- even with empty string args.
        if sound:
            fcm_payload['data']['sound'] = sound

        if extra_kwargs:
            fcm_payload.update(extra_kwargs)

        if extra_notification_kwargs:
            fcm_payload['data'].update(extra_notification_kwargs)

        # Do this if you only want to send a data message.
        # if remove_notification:
        #     del fcm_payload['data']
        # if os_type == 0:
        #     fcm_payload['notification'].update(fcm_payload['data'])
        return self.json_dumps(fcm_payload)

    def do_request(self, payload, timeout):
        print ('-------------------------------------')
        print (payload)

        if self.FCM_REQ_PROXIES:
            response = requests.post(self.FCM_END_POINT, headers=self.request_headers(), data=payload,
                                     proxies=self.FCM_REQ_PROXIES, timeout=timeout)
        else:
            response = requests.post(self.FCM_END_POINT, headers=self.request_headers(), data=payload, timeout=timeout)
        if 'Retry-After' in response.headers and int(response.headers['Retry-After']) > 0:
            sleep_time = int(response.headers['Retry-After'])
            time.sleep(sleep_time)
            return self.do_request(payload, timeout)
        return response

    def send_request(self, payloads=None, timeout=None):
        self.send_request_responses = []
        for payload in payloads:
            response = self.do_request(payload, timeout)
            self.send_request_responses.append(response)

    def parse_responses(self):
        """
        Returns a python dict of multicast_ids(list), success(int), failure(int), canonical_ids(int),
        results(list) and optional topic_message_id(str but None by default)
        """
        response_dict = {
            'multicast_ids': list(),
            'success': 0,
            'failure': 0,
            'canonical_ids': 0,
            'results': list(),
            'topic_message_id': None
        }

        for response in self.send_request_responses:
            if response.status_code == 200:
                """
                Parses the json response sent back by the
                server and tries to get out the important return variables
                """
                if 'content-length' in response.headers and int(response.headers['content-length']) <= 0:
                    raise FCMServerError("FCM server connection error, the response is empty")
                else:
                    parsed_response = response.json()

                    multicast_id = parsed_response.get('multicast_id', None)
                    success = parsed_response.get('success', 0)
                    failure = parsed_response.get('failure', 0)
                    canonical_ids = parsed_response.get('canonical_ids', 0)
                    results = parsed_response.get('results', [])
                    message_id = parsed_response.get('message_id', None)  # for topic messages
                    if message_id:
                        success = 1
                    if multicast_id:
                        response_dict['multicast_ids'].append(multicast_id)
                    response_dict['success'] += success
                    response_dict['failure'] += failure
                    response_dict['canonical_ids'] += canonical_ids
                    response_dict['results'].extend(results)
                    response_dict['topic_message_id'] = message_id
            elif response.status_code == 401:
                raise AuthenticationError("There was an error authenticating the sender account")
            elif response.status_code == 400:
                raise InternalPackageError(response.text)
            else:
                raise FCMServerError("FCM server is temporarily unavailable")
        return response_dict

    def notify_single_device(self,
                             registration_id=None,
                             message_body=None,
                             message_title=None,
                             message_icon=None,
                             sound=None,
                             condition=None,
                             collapse_key=None,
                             delay_while_idle=False,
                             time_to_live=None,
                             restricted_package_name=None,
                             low_priority=False,
                             dry_run=False,
                             data_message=None,
                             click_action=None,
                             badge=None,
                             color=None,
                             tag=None,
                             body_loc_key=None,
                             body_loc_args=None,
                             title_loc_key=None,
                             title_loc_args=None,
                             content_available=None,
                             timeout=5,
                             extra_notification_kwargs=None,
                             os_type=0,
                             extra_kwargs={}):

        if registration_id is None:
            raise InvalidDataError('Invalid registration ID')

        payload = self.parse_payload(registration_ids=[registration_id],
                                     message_body=message_body,
                                     message_title=message_title,
                                     message_icon=message_icon,
                                     sound=sound,
                                     condition=condition,
                                     collapse_key=collapse_key,
                                     delay_while_idle=delay_while_idle,
                                     time_to_live=time_to_live,
                                     restricted_package_name=restricted_package_name,
                                     low_priority=low_priority,
                                     dry_run=dry_run, data_message=data_message, click_action=click_action,
                                     badge=badge,
                                     color=color,
                                     tag=tag,
                                     body_loc_key=body_loc_key,
                                     body_loc_args=body_loc_args,
                                     title_loc_key=title_loc_key,
                                     title_loc_args=title_loc_args,
                                     content_available=content_available,
                                     extra_notification_kwargs=extra_notification_kwargs,
                                     os_type=os_type,
                                     **extra_kwargs)

        self.send_request([payload], timeout)
        return self.parse_responses()
