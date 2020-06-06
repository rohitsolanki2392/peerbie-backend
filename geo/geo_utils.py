from django.conf import settings
from django.contrib.gis.measure import D
from django.contrib.auth.models import User
from devices.models import Device, Record
from .models import City

DEFAULT_RELEVANCE_RADIUS = D(mi=settings.DEFAULT_RELEVANCE_RADIUS_MI).m


def find_relevant_users(point, radius=DEFAULT_RELEVANCE_RADIUS):
    """
    Finds consumers and devices around an area, respecting the default radius defined
    in the settings.
    """

    cities = City.objects.filter(point__distance_lte=(
        point, D(m=DEFAULT_RELEVANCE_RADIUS)))
    users = User.objects.filter(profile__city__in=cities).distinct()

    return users


def find_relevant_devices(offer, dict_devices, radius=DEFAULT_RELEVANCE_RADIUS):

    # devices = []
    for d in Device.objects.filter(token__isnull=False).distinct():
        if Record.objects.filter(device=d, point__isnull=False).order_by('-created').exists():
            r = Record.objects.filter(
                device=d, point__isnull=False).order_by('-created')[0]
            send_notification = True
            if r.device.user and r.device.user.merchants.exists():
                send_notification = False
            if send_notification:
                distance = find_distance_between_points(
                    r.point.x, r.point.y, offer.location.point.x, offer.location.point.y)
                if distance < DEFAULT_RELEVANCE_RADIUS:
                    if d.udid in dict_devices and dict_devices[d.udid][2] > distance:
                        dict_devices[d.udid][0] = offer
                        dict_devices[d.udid][2] = distance
                    elif d.udid not in dict_devices:
                        dict_devices[d.udid] = [offer, d, distance]

    return dict_devices


def find_distance_between_points(lon1, lat1, lon2, lat2):
    """
    Calculate the great network distance between two points
    on the earth (specified in decimal degrees)
    """
    from math import radians, cos, sin, asin, sqrt
    # convert decimal degrees to radians
    lon1, lat1, lon2, lat2 = map(radians, [lon1, lat1, lon2, lat2])
    # haversine formula
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    a = sin(dlat / 2)**2 + cos(lat1) * cos(lat2) * sin(dlon / 2)**2
    c = 2 * asin(sqrt(a))
    m = 6367 * c * 1000
    return m
