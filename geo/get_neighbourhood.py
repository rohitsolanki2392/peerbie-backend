"""https://python-overpy.readthedocs.io/en/latest/introduction.html#installation."""

import time

import peerbie.celery as peerbie_celery

from django.contrib.gis.geos import Point
from django.db.models import Q

from geo.models import City, Country, GeoDataSource, State
from unidecode import unidecode
import overpy
import requests

api = overpy.Overpass()
source, created = GeoDataSource.objects.get_or_create(name="Openstreet")
source.save()

# response = api.query("""[out:json];area["ISO3166-2"="IN-KL"]
# ["admin_level"="4"];(rel["name"="Palghat"](area);)->.center;node(around.center:10000)["place"];out;""")


def get_duplicate_cities(cities):
    """Make a dict that lists duplicate cities."""
    cities_dict = {}
    for city in cities:
        city_name = unidecode(city.name.encode("utf-8").decode("utf-8"))
        if cities_dict.get(city_name):
            duplicate_list = cities_dict.get(city_name)
            duplicate_list.append(city)
            cities_dict[city_name] = duplicate_list
        else:
            cities_dict[city_name] = [city]
    return cities_dict


def merge_duplicate_cities(cities_list):
    """
    Replace all related fields of a list of cities with original cities.

    Merge cities. Original city will be take as the first city in the list.
    """
    if not cities_list or len(cities_list) == 1:
        return False
    original_city = cities_list[0]
    for city in cities_list[1:]:
        links = [
            rel.get_accessor_name() for rel in city._meta.get_all_related_objects()
        ]
        for link in links:
            objects = getattr(city, link).all()
            # print link
            for object in objects:
                if isinstance(object, City):
                    if getattr(object, "parent_city", None):
                        object.parent_city = original_city
                elif getattr(object, "city", None):
                    object.city = original_city
                    object.save()
                elif getattr(object, "location", None):
                    object.location = original_city
                    object.save()
        try:
            city.delete()
        except Exception as e:
            print("Cant delete: ", city, e)


def map_unmapped_cities(isolated_cities, sleep_time=1):
    """Use nominatim to find unmapped cities."""
    unmapped_cities = []
    mapped_cities = []
    for city in isolated_cities:
        response = requests.get(
            "https://nominatim.openstreetmap.org/search?q="
            + city.name
            + "&format=geocodejson"
        )
        data_list = response.json().get("features")
        if data_list:
            for data in data_list:
                label = data["properties"]["geocoding"]["label"]
                found = False
                for name in label.split(","):
                    mappable_cities = City.objects.filter(
                        name=name.strip(), country=city.country
                    ).exclude(pk=city.pk)
                    if mappable_cities.filter(is_parent=True).exists():
                        mappable_parent = mappable_cities.filter(is_parent=True).first()
                        city.parent_city = mappable_parent
                        city.save()
                        found = True
                        mapped_cities.append(city)
                    else:
                        print(label, mappable_cities)
                if not found:
                    print(
                        "Couldnt find",
                        city.name,
                        data["properties"]["geocoding"]["type"],
                    )
                    unmapped_cities.append(city)
            time.sleep(1)
    return {"mapped": mapped_cities, "unmapped": unmapped_cities}


def get_states(iso_country):
    """Get all states in a given country."""
    country = Country.objects.get(code=iso_country)

    response = api.query(
        """
        [out:json];
        area["ISO3166-1"="{0}"];
        (rel(area)["admin_level"="4"];);
        out;
        """.format(
            iso_country.upper()
        )
    )
    states_list = []

    for state in response.relations:
        state = state.tags
        name = state.get("name")
        name_en = state.get("name:en")
        query_set = State.objects.filter(country=country)
        if state.get("ISO3166-2"):
            if query_set.filter(name=name).exists():
                state_obj = query_set.filter(name=name).first()
                print("updated state " + name)
            elif query_set.filter(name=name_en).exists():
                state_obj = query_set.filter(name=name_en).first()
                print("updated state " + name_en)
            elif query_set.filter(Q(name=name_en) | Q(name=name)).exists():
                state_obj = query_set.filter(Q(name=name_en) | Q(name=name)).first()
                print("updated state " + name_en)
            else:
                state_obj, created = State.objects.get_or_create(
                    name=name, country=country, source_id=source.id
                )

                print("added state " + name)
            state_obj.isocode = state["ISO3166-2"]

            state_obj.long_name = state.get("name")
            state_obj.save()
            states_list.append(state_obj)
    return states_list


@peerbie_celery.app.task
def get_state_cities(state, admin_level="6"):
    """Get parent cities in a state."""
    state.fetched = False
    state.is_fetching = True
    existing_data = get_duplicate_cities(City.objects.filter(state=state))
    iso_state = state.isocode
    data_fetched = False
    sleep_time = 5

    def pause_and_wait():
        """When OSM server is on load, pause few seconds."""
        print("Server busy! pausing {0} seconds..".format(sleep_time))
        time.sleep(sleep_time)

    while not data_fetched:
        try:
            response = api.query(
                """[out:json];area["ISO3166-2"="{0}"];(rel(area)["admin_level"="{1}"];);out;""".format(
                    iso_state.upper(), admin_level
                )
            )
            data_fetched = True
        except overpy.exception.OverpassTooManyRequests:
            pause_and_wait()
            data_fetched = False
            sleep_time += 1
        except overpy.exception:
            pause_and_wait()
            data_fetched = False
            sleep_time += 1
        except overpy.exception.OverpassGatewayTimeout:
            pause_and_wait()
            data_fetched = False
            sleep_time += 1
        except overpy.exception.OverpassUnknownHTTPStatusCode:
            pause_and_wait()
            data_fetched = False
            sleep_time += 1
        except overpy.exception.OverPyException:
            pause_and_wait()
            data_fetched = False
            sleep_time += 1
    city_list = []
    for city in response.relations:
        city = city.tags
        name = city.get("name")  # if city.get('name:en') else city.get('name')
        name_en = city.get("name:en")
        # name = name.encode('utf-8').strip()
        print(city)
        if name:
            try:
                encoded_name = unidecode(name.decode("utf-8"))
            except Exception:
                encoded_name = unidecode(name.encode("utf-8").decode("utf-8"))
            if City.objects.filter(
                name=name, state=state, country=state.country
            ).exists():
                city_obj = City.objects.filter(
                    name=name, state=state, country=state.country
                ).first()
                print("Found " + name + " in DB")
            elif existing_data.get(encoded_name):
                print(name + " Not Found in DB But Found " + encoded_name)
                city_obj = existing_data.get(encoded_name)[0]
            else:
                city_obj, created = City.objects.get_or_create(
                    name=name, state=state, country=state.country, source_id=source.id
                )
            city_obj.name_en = name_en
            city_obj.parent_city = None
            city_obj.is_parent = True
            city_obj.save()

            city_list.append(city_obj)
    state.fetched = True
    state.is_fetching = False
    state.save()
    return city_list


@peerbie_celery.app.task
def get_nearby_cities(parent_city, parent_cities=[], admin_level="6"):
    """Get neighbourhood cities for a given parent city."""
    parent_city.fetched = False
    parent_city.is_fetching = True
    existing_data = get_duplicate_cities(
        City.objects.filter(country=parent_city.country, is_parent=False)
    )

    data_fetched = False
    sleep_time = 5
    while not data_fetched:
        try:
            response = api.query(
                '[out:json]; (area["ISO3166-2"="'
                + parent_city.state.isocode
                + '"];)->.state;(area["name"="'
                + parent_city.name
                + '"];)->.city;(node["place"](area.state)(area.city););out;'
            )
            data_fetched = True
        except overpy.exception.OverpassTooManyRequests:
            print("Server busy! pausing {0} seconds..".format(sleep_time))
            time.sleep(sleep_time)
            data_fetched = False
            sleep_time += 1
        except overpy.exception:
            print("Server busy! pausing {0} seconds..".format(sleep_time))
            time.sleep(sleep_time)
            data_fetched = False
            sleep_time += 1
    cities = []
    print("Cities Fetched: ", len(response.nodes))
    for city in response.nodes:
        city_data = city.tags
        name = city_data.get(
            "name"
        )  # if city_data.get('name:en') else city_data.get('name')
        name_en = city_data.get("name:en")
        if name:
            created = False
            try:
                encoded_name = unidecode(name.decode("utf-8"))
            except Exception:
                encoded_name = unidecode(name.encode("utf-8").decode("utf-8"))
            if City.objects.filter(
                name=name, state=parent_city.state, country=parent_city.state.country
            ).exists():
                city_obj = City.objects.filter(
                    name=name,
                    state=parent_city.state,
                    country=parent_city.state.country,
                ).first()
                created = False
            elif existing_data.get(encoded_name):
                print(name + " Not Found in DB But Found " + encoded_name)
                city_obj = existing_data.get(encoded_name)[0]
            else:
                city_obj, created = City.objects.get_or_create(
                    name=name,
                    state=parent_city.state,
                    country=parent_city.state.country,
                    source_id=source.id,
                )
            if not city_obj.is_parent:
                city_obj.parent_city = parent_city
            if parent_cities and not (city_obj in parent_cities):
                city_obj.parent_city = parent_city
            if created:
                city_obj.parent_city = parent_city
            city_obj.point = Point(int(city.lat), int(city.lon))
            city_obj.name_en = name_en
            city_obj.save()

            cities.append(city_obj)
    parent_city.fetched = True
    parent_city.is_fetching = False
    parent_city.save()
    return cities


def parse_country(country_iso):
    """Populate all neighbourhood for a county."""
    states = get_states(country_iso)
    cities_list = []
    for state in states:
        print("Fetching cities in " + state.name)
        data_fetched = False
        sleep_time = 10
        while not data_fetched:
            try:
                cities_list += get_state_cities(state)
                data_fetched = True
            except overpy.exception.OverpassTooManyRequests:
                print("Server busy! pausing {0} seconds..".format(sleep_time))
                time.sleep(sleep_time)
                data_fetched = False
                sleep_time += 5
                print("Resume: Fetching cities in" + state.name)

        time.sleep(1)
    for city in cities_list:
        print("Fetching cities in", city.name, city.state.isocode)
        data_fetched = False
        sleep_time = 5
        while not data_fetched:
            try:
                get_nearby_cities(city, cities_list)
            except overpy.exception.OverpassTooManyRequests:
                print("Server busy! pausing {0} seconds..".format(sleep_time))
                time.sleep(sleep_time)
                data_fetched = False
                sleep_time += 1
                print("Resume: Fetching cities in", city.name, city.state.isocode)


def get_state_neighbourhoods(state, refetch=False, admin_level="6"):
    """Get all neighbourhood cities for all parent cities of given state."""
    state.fetched = False
    state.is_fetching = True
    print("Fetching cities in " + state.name)
    parent_cities = get_state_cities(state, admin_level)
    for parent_city in parent_cities:
        data_fetched = False
        sleep_time = 10

        print("Fetching cities in", parent_city.name, parent_city.state.isocode)
        if not refetch and parent_city.fetched:
            continue
        while not data_fetched:
            try:
                get_nearby_cities(parent_city)
                data_fetched = True
            except overpy.exception:
                print("Server busy.. pausing {0} seconds..".format(sleep_time))
                time.sleep(sleep_time)
                sleep_time += 5
                data_fetched = False

            except overpy.exception.OverpassGatewayTimeout:
                print("Server busy.. pausing {0} seconds..".format(sleep_time))
                time.sleep(sleep_time)
                sleep_time += 5
                data_fetched = False

            except overpy.exception.OverpassUnknownHTTPStatusCode:
                print("Server busy.. pausing {0} seconds..".format(sleep_time))
                time.sleep(sleep_time)
                sleep_time += 5
                data_fetched = False

            except overpy.exception.OverpassTooManyRequests:
                print("Server busy.. pausing {0} seconds..".format(sleep_time))
                time.sleep(sleep_time)
                sleep_time += 5
                data_fetched = False
            except Exception:
                print("Server busy.. pausing {0} seconds..".format(sleep_time))
                time.sleep(sleep_time)
                sleep_time += 5
                data_fetched = False
    state.fetched = True
    state.is_fetching = False
    state.save()


def get_nearby_cities_country(country_iso):
    """Populate neighbourhoods for existing cities in db for a given country."""
    cities = City.objects.filter(country__code=country_iso, parent_city=None)

    for city in cities:
        if city.state.isocode:
            print("Fetching cities in", city.name, city.state.isocode)
            try:
                get_nearby_cities(city)
            except overpy.exception.OverpassTooManyRequests:
                print("Server busy. pausing..")
                time.sleep(15)
                print("Resume: Fetching cities in", city.name, city.state.isocode)
                get_nearby_cities(city)
            time.sleep(3)
