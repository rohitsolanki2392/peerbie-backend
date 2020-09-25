import logging
import re

from django.conf import settings
from django.http import QueryDict
from django.contrib.gis.geos import Point

from .models import Device, Record
from geo.models import City
from geo.geo_utils import find_distance_between_points
from .tasks import log_device


RECORD_LOCATION_DISTANCE = getattr(
    settings, 'DEVICE_RECORD_LOCATION_DISTANCE_M', 100)

OS_REGEXES = (
    (Device.OperatingSystems.ANDROID.value, re.compile(r'Android')),
    (Device.OperatingSystems.IOS.value, re.compile(r'iOS|iPhone|iPad|iPhone'))
)


class Logger(object):

    @classmethod
    def log(cls, view, user=None, force_log=False):
        """
        Extract device information from requests. This could be an Android
        registration ID or an iOS APNS.
        """
        location = cls.extract_location(view.request)

        access_level = view.request.META.get(
            'HTTP_X_ACCESS_LEVEL', 'user').upper()
        udid, os, token, email, city, network = cls.extract_device(view.request)
        print ("----------------------------")
        print (udid, os, token, email, city, network)

        if not token:
            return None

        # FIX ME: This is only done to log the app and os version to device_log table
        # Once this feature is removed, remove this logic
        # os_version = cls.get_os_version(view.request)
        # app_version = cls.get_device_version(view.request)

        create_record = True
        if view.request.method == 'GET':
            sensor = view.request.GET.get('sensor', '0')
            if sensor.upper() in ['0', 'FALSE']:
                create_record = False
        if user:
            user = str(user.id)
        if not network and view.network:
            network = view.network.uid
        log_device(create_record, os, udid, token, user, email, city, network, location)

        # if udid and (os is not None):
        #         try:
        #             # Once the device_log is modified to remove os/app version, stop sending os_version, app_version and
        #             # make needed changes
        #             device = Device.retrieve(os, udid, token, user, email, city,
        #                                      access_level, os_version, app_version, network)
        #             if create_record and location:
        #                 records = Record.objects.filter(
        #                     device=device).order_by('-created')
        #                 if records and records[0].point:
        #                     if records[0].point:
        #                         if find_distance_between_points(
        #                                 records[0].point.y, records[0].point.x,
        #                                 location.y, location.x) > RECORD_LOCATION_DISTANCE:
        #                             if Device.objects.filter(udid=device.udid).exists():
        #                                 Record.create(device, location=location)
        #                 else:
        #                     if Device.objects.filter(udid=device.udid, token=token).exists():
        #                         Record.create(device, location=location)
        #         except Exception as e:
        #             logger = logging.getLogger('important.devices.logging')
        #             # print "Error while logging device information, UDID: %s" % udid
        #             logger.error("Error while logging device information,  UDID : '%s' token: '%s'" % (
        #                 udid, token), exc_info=e)

        #---------------------
        # if location and view.user:
        #     # Save the location of user
        #     view.user.profile.point = location
        #     # view.user.profile.save()

    @classmethod
    def extract_location(cls, request):
        """
        Extracts the GPS location from a request. So far this contemplates only
        two scenarios: GET requests specifying the `near` parameter and POST
        requests sending `latitude` and `longitude` parameters.

        Returns: a Reward or None.
        """

        if request.method == 'POST':
            return cls._extract_coordpair(request.POST)
        elif request.method == 'GET':
            return cls._extract_near(request.GET)
        else:
            return cls._extract_coordpair(cls._decode_data(request))

        return None

    @classmethod
    def extract_device(cls, request):
        """
        Extracts the UDID, operating system and notification token (if present) of
        the mobile making the request.

        Returns a tuple (udid, os, notification_token, email)
        """
        invalid = (None, None, None, '', None, None)

        # Parse the request, depending on method
        if request.method == 'POST':
            data = request.POST
        elif request.method == 'GET':
            data = request.GET
        else:
            data = cls._decode_data(request)


        # Detect operating system
        os = None
        agent = request.META.get('HTTP_USER_AGENT', '')
        for reos, regex in OS_REGEXES:
            if regex.search(agent):
                os = reos
        if not os:
            from user_agents import parse
            agent = parse(agent)
            if agent.is_pc:
                os = Device.OperatingSystems.DESKTOP.value

        # Email if present
        email = data.get('email', '')
        city = data.get('location', None)
        network = data.get('app_id', None)
        if city and not City.objects.filter(uid=city).exists():
            city = None
        if 'udid' in data:
            token = data.get('gcmid', None) or data.get('apns', None)
            return (data['udid'], os, token, email, city, network)
        else:
            return invalid

    @classmethod
    def _decode_data(cls, request):
        """Returns a QueryDict for a request other than GET or POST"""

        try:
            return QueryDict(request.raw_post_data)
        except:
            return {}

    @classmethod
    def _extract_near(cls, data):
        """Parse a latitude,longitude string"""

        string = data.get('near', '')
        try:
            lst = string.strip().split(',')
            lat, lon = (float(lst[0]), float(lst[1]))
            return (lon, lat)
        except:
            pass
        return None

    @classmethod
    def _extract_coordpair(cls, data):
        """Parses `lat` and `lon` parameters into a Reward"""

        lat = data.get('lat', None)
        lon = data.get('lon', None)
        sensor = data.get('sensor', None)

        # Only bother if the data is valid
        if (lat is not None) and (lon is not None) and (sensor is not None):
            lat, lon = (float(lat), float(lon))
            return (lon, lat)

        return None

    @classmethod
    def get_device_version(cls, request):
        """ Extracts the device version from request"""
        http_user_agent = request.META.get('HTTP_USER_AGENT', '')
        device_version = re.search(
            '(peerbie|PeerBie) ([\d.]+)', http_user_agent)
        return device_version.group(2) if device_version else '0.0'

    @classmethod
    def get_os_version(cls, request):
        """ Extracts the device version from request"""
        http_user_agent = request.META.get('HTTP_USER_AGENT', '')
        regex = re.compile(r'(OS (\d+.\d+.\d+))|(Android (\w\d+.\d+))')
        if regex.search(http_user_agent):
            os_version = [i for i in regex.search(
                http_user_agent).groups() if bool(i)][-1]
        else:
            os_version = None

        return os_version
