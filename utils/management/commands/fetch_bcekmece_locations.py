import re
import requests
import pytz
import json
import math
from datetime import datetime
from bs4 import BeautifulSoup
from thefuzz import fuzz
from django.core.management.base import BaseCommand
from django.contrib.gis.geos import Point
from django.utils import timezone
from django.contrib.auth.models import User
from django.conf import settings

from posts.models import Post, Category, PostAttachment
from uploads.models import Upload
from networks.models import Network
from networks.forms import LocationFormForCron
from network_settings.models import LocationCategory, Location


def get_similarity_score(loc1, loc2):
    score = fuzz.token_set_ratio(loc1, loc2) # Or fuzz.WRatio(loc1, loc2)
    # print("Foursquare:" , loc1, "B.Cekmece:", loc2, "Score:", score)
    return score




# --- Threshold for "close enough" ---
# Define what you consider "close" (e.g., within 50 meters for a single building)
threshold_meters = 50
threshold_km = threshold_meters / 1000


def haversine_distance(lat1, lon1, lat2, lon2):
    """
    Calculate the distance between two points on Earth using the Haversine formula.

    Args:
        lat1 (float): Latitude of the first point in degrees.
        lon1 (float): Longitude of the first point in degrees.
        lat2 (float): Latitude of the second point in degrees.
        lon2 (float): Longitude of the second point in degrees.

    Returns:
        float: Distance between the two points in kilometers.
    """
    R = 6371.0 # Radius of Earth in kilometers

    lat1_rad = math.radians(lat1)
    lon1_rad = math.radians(lon1)
    lat2_rad = math.radians(lat2)
    lon2_rad = math.radians(lon2)

    dlon = lon2_rad - lon1_rad
    dlat = lat2_rad - lat1_rad

    a = math.sin(dlat / 2)**2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    distance = R * c
    return distance


def extract_data_from_string(input_string):
    """
    Extracts a hexadecimal-like string (e.g., UUID-like) from an XML-like string.

    Args:
        input_string (str): The input string, potentially containing XML tags.

    Returns:
        str or None: The extracted hexadecimal string if found, otherwise None.
    """
    # This regex looks for a sequence of 32 hexadecimal characters (0-9, a-f, A-F)
    # It's flexible enough to match UUIDs without hyphens or similar long hex strings.
    # The pattern is inside a non-capturing group (?:...) followed by a capturing group (...)
    # to specifically extract the hex string.
    match = re.search(r'>([0-9a-fA-F]{32})<', input_string)
    if match:
        return match.group(1) # group(1) contains the content of the first capturing group
    return None


class Command(BaseCommand):
    help = "Fetches events from bcekmece API and creates Post instances"


    def get_value(self, column_name, data):
        return [cell for cell in data['Cells'] if cell['ColumnName'] == column_name][0]['Value']

    def handle(self, *args, **options):
        session_url = f"https://keos.bcekmece.bel.tr/BELNET/LogonService.asmx/Login?username={settings.BC_USERNAME}&password={settings.BC_PASSWORD}"
        resp = requests.get(session_url)
        resp.raise_for_status()

        data = resp.text
        session_id = extract_data_from_string(data)

        page_count = 1000
        start_index = 0
        for _ in range(15):
            url = f"https://keos.bcekmece.bel.tr/BELNET/gisapi/query/query?queryname=kr_poi.Sorgusu&sessionid={session_id}&startReadIndex={start_index}&pageCount={page_count}&applyPagination=true"
            start_index = start_index + page_count
            
            network = Network.objects.get(uid="9405571b-8df0-4ea6-80cf-5a4ff294874b")
            user = User.objects.get(username='bucep@bcekmece.bel.tr')
            resp = requests.get(url)
            resp.raise_for_status()

            data = resp.json()
            # print(locations)
            # with open('/home/anoop/Downloads/data.json', 'r') as f:
            # data = json.load(f)
            for row in data['Rows']:
                bucep_id = self.get_value('kr_poi.objectid', row)
                if Location.objects.filter(bucep_id=bucep_id).exists():
                    print(f"Skipped (exists): {bucep_id}")
                    continue

                name = self.get_value('kr_poi.adi', row)
                lat = self.get_value('kr_poi.lat', row)
                long = self.get_value('kr_poi.lon', row)
                # address = self.get_value('kr_poi.adres', row)
                # print(bucep_id, name, lat, long, address, category)
                fs_search_url = f'https://api.foursquare.com/v2/venues/explore?query={name}&near={lat},{long}&radius=600&client_id={settings.FOUR_SQ_CLIENT_ID}&client_secret={settings.FOUR_SQ_CLIENT_SECRET}&v=20250712&limit=50'
                resp = requests.get(fs_search_url)
                location_data = {"name": name, "bucep_id": bucep_id, "latitude": lat, "longitude": long}
                if resp.status_code == 200:
                    fs_resp = resp.json()
                    fs_venues = fs_resp['response']['groups'][0]['items']
                    best_match_venue = None
                    max_score = 0

                    for venue_data in fs_venues:
                        venue_name = venue_data['venue']['name']
                        venue_lat = venue_data['venue']['location']['lat']
                        venue_long = venue_data['venue']['location']['lng']
                        score = get_similarity_score(venue_name, name)
                        distance_km = haversine_distance(lat, long, venue_lat, venue_long)
                        if score > max_score and distance_km <= threshold_km:
                            max_score = score
                            best_match_venue = venue_data

                    if best_match_venue and max_score >= 90:
                        venue = best_match_venue
                        venue_id = venue['venue']['id']
                        venue_name = venue['venue']['name']
                        venue_lat = venue['venue']['location']['lat']
                        venue_long = venue['venue']['location']['lng']
                        venue_cross_street = venue['venue']['location'].get('crossStreet')
                        venue_address = venue['venue']['location'].get('address')
                        venue_city = venue['venue']['location'].get('city')
                        venue_state = venue['venue']['location'].get('state')
                        venue_country = venue['venue']['location']['country']
                        venue_postal_code = venue['venue']['location'].get('postalCode')
                        try:
                            venue_category = venue['venue']['categories'][0]['name']
                            venue_category_id = venue['venue']['categories'][0]['id']
                            print(f"Max Matching Location (Score: {max_score}): ", name, venue_name, venue_category_id, venue_cross_street or venue_address, venue_category)
                            category = LocationCategory.objects.filter(category_id=venue_category_id).first()
                            if not category:
                                category = LocationCategory.objects.create(name=venue_category, category_id=venue_category_id)
                        except:
                            category = None

                        location_data.update({
                            "venue_id": venue_id,
                            "address": venue_address,
                            "city": venue_city,
                            "state": venue_state,
                            "country": venue_country,
                            "postal_code": venue_postal_code,
                            "cross_street": venue_cross_street, 
                        })

                        if category:
                            location_data['category'] = str(category.category_id)
                            
                form = LocationFormForCron(location_data)
                if form.is_valid():
                    location = form.save()
                    location.source=Location.Sources.BUCEP.value
                    location.bucep_id = bucep_id
                    location.save()
                    form.save_m2m(location, user=user)
                    form.save_details(location)
                    network.locations.add(location)
                else:
                    print(form.errors)

                