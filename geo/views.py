from api.exceptions import ErrorBadRequest
from api.views import BaseView

from django.contrib.gis.geos import Point
from django.core.cache import cache
from django.urls import reverse
from django.views.decorators.csrf import csrf_protect
from rest_framework import generics
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils.translation import ugettext as _
from django.views.generic import ListView, TemplateView
from django.views.generic.edit import CreateView
from django.contrib.gis.db.models.functions import GeometryDistance


from rest_framework.response import Response
from rest_framework import status

from geo.forms import CityForm
from geo.get_neighbourhood import get_nearby_cities, get_state_cities

from geo.models import City, Country, GeoDataSource, Locale, State, Timezone

from geo.serializers import (
    CountrySerializer,
    CitySerializer,
    LocaleSerializer,
    TimezoneSerializer,
)


class ParseError(Exception):
    pass


class CityListView(BaseView):

    serializer_class = CitySerializer

    def parse_point(self, string):
        """Parse a latitude,longitude pair"""
        try:
            latitude, longitude = string.split(",")
            latitude, longitude = (float(latitude), float(longitude))
            return Point(latitude, longitude, srid=4326)
        except:
            raise ErrorBadRequest("Invalid near parameter")

    def filter_results(self, queryset):
        params = self.request.GET

        # Fulltext filter
        query = params.get("query", "")
        queryset = queryset.name_fulltext(query) | queryset.filter(
            name__icontains=query
        )

        return queryset

    def search(self):
        """
        Search Cities in the database using the data sent through request.GET
        """
        queryset = None
        point = None

        params = self.request.GET
        query = params.get("query", None)
        near = params.get("near", None)
        use_distance = False
        country = None
        if near and not query:
            try:
                point = self.parse_point(near)
                use_distance = True
                country = Country.objects.filter(poly__contains=point).first()
                if country:
                    queryset = City.objects.filter(verified=True, country=country)
            except:
                raise ErrorBadRequest(_("Invalid near parameter"))

        if not queryset:
            queryset = City.objects.filter(verified=True)
        # if not country and self.user.is_authenticated:
        #     country = self.user.profile.country
        #     if country:
        #         queryset = queryset.filter(country=country)

        # Apply filters and request
        queryset = self.filter_results(queryset)

        # Filter by distance
        if use_distance:
            queryset = queryset.annotate(
                distance=GeometryDistance("point", point)
            ).order_by("distance")[0:20]
        else:
            queryset.values_list("name")
            queryset = queryset.only("name")[0:20]  # Only show the closest 10

        return queryset

    def get(self, request):
        try:
            result = self.search()
            resp = {
                "count": 20,
                "next": None,
                "previous": None,
                "results": CitySerializer(result, many=True).data,
            }
            return Response(resp)
        except ParseError as e:
            raise ErrorBadRequest(e.message)


class CityDetailView(BaseView):
    # "Simple Detail view just for completeness"
    serializer_class = CitySerializer

    def get(self, request, city_uid):
        city = get_object_or_404(City, pk=city_uid)
        serializer = CitySerializer(instance=city)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class CountryListView(generics.GenericAPIView):
    """
    Displays all the countries that lies within the given near polygon area.

    url: alpha/geo/countries/
    """

    serializer_class = CountrySerializer
    queryset = Country.objects.all()

    def paginate(self, queryset):
        """Paginator for all views."""

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.serializer_class(page, many=True)
            return self.get_paginated_response(serializer.data)
        else:
            serializer = self.serializer_class(
                queryset, many=True, network=self.network, user=self.user
            )
        return Response(serializer.data)

    def parse_point(self, string):
        """Parse a latitude,longitude pair"""
        try:
            latitude, longitude = string.split(",")
            latitude, longitude = (float(latitude), float(longitude))
            return Point(longitude, latitude, srid=4326)
        except:
            raise ErrorBadRequest(_("Invalid near parameter"))

    def filter_results(self, queryset):
        params = self.request.GET

        # Parse location
        near = params.get("near", None)
        if near:
            try:
                point = self.parse_point(near)
                queryset = queryset.filter(poly__contains=point)
            except:
                raise ErrorBadRequest(_("Invalid near parameter"))

        # Fulltext filter
        query = params.get("query", "")
        if query:
            queryset = queryset.filter(name__icontains=query)

        return queryset

    def search(self):
        """
        Search Cities in the database using the data sent through request.GET
        """

        queryset = Country.objects.all()
        # Apply filters and request
        queryset = self.filter_results(queryset)

        return queryset

    def get(self, request):
        try:
            result = self.search()
            query = self.request.GET.get("query", None)
            if query is None:
                if "country_qs" in cache:
                    return self.paginate(cache.get("country_qs"))
                    # return Response()
                else:
                    # resp = CountrySerializer(result, many=True).data
                    cache.set("country_qs", result)
                return self.paginate(result)
            else:
                return self.paginate(result)
        except ParseError as e:
            raise ErrorBadRequest(e.message)


class CountryDetailView(generics.GenericAPIView):
    """
    Get the details of country with the given country code.

    url: alpha/geo/countries/<code>/
    """

    serializer_class = CountrySerializer

    def get(self, request, code):
        country = get_object_or_404(Country, code=code.upper())
        serializer = CountrySerializer(instance=country)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class CountrySupportedLangaugesView(BaseView):
    """
    Reterives the supported languages for country with the given country code.

    url: alpha/geo/countries/<code>/supported_languages/
    """

    serializer_class = LocaleSerializer

    def get(self, request, code):
        country = get_object_or_404(Country, code=code.upper())
        queryset = Locale.objects.filter(
            id__in=country.locales.filter(closest__isnull=False).values_list(
                "closest", flat=True
            )
        )
        return self.paginate(queryset)

class CountryNeighbourhood(TemplateView):
    template_name = "country_neighbourhood.html"

    # @method_decorator(network_edit_required)
    def dispatch(self, request, *args, **kwargs):
        return super(CountryNeighbourhood, self).dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super(CountryNeighbourhood, self).get_context_data(**kwargs)

        country_uid = kwargs.get("country_uid")
        country = get_object_or_404(Country, pk=country_uid)
        states = State.objects.filter(country=country)
        cities_count = {}
        for state in states:
            cities_count[str(state.uid)] = City.objects.filter(
                state=state, parent_city=None
            ).count()
        context.update(
            {"states": states, "country": country, "cities_count": cities_count}
        )
        return context


class StateNeighbourhood(ListView):
    template_name = "state_neighbourhood.html"
    model = City
    paginate_by = 10

    def get_queryset(self):
        # country_uid = self.kwargs.get('country_uid')
        # country = get_object_or_404(Country, pk=country_uid)
        state_uid = self.kwargs.get("state_uid")
        state = get_object_or_404(State, pk=state_uid)
        queryset = City.objects.filter(state=state, is_parent=True)
        return queryset

    # @method_decorator(network_edit_required)
    def dispatch(self, request, *args, **kwargs):
        return super(StateNeighbourhood, self).dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super(StateNeighbourhood, self).get_context_data(**kwargs)
        country_uid = self.kwargs.get("country_uid")
        country = get_object_or_404(Country, pk=country_uid)
        state_uid = self.kwargs.get("state_uid")
        state = get_object_or_404(State, pk=state_uid)
        context.update({"state": state, "country": country})
        return context


class CityNeighbourhood(ListView):
    template_name = "city_neighbourhood.html"
    model = City
    paginate_by = 10

    def get_queryset(self):

        # country_uid = self.kwargs.get('country_uid')
        # country = get_object_or_404(Country, pk=country_uid)
        state_uid = self.kwargs.get("state_uid")
        city_uid = self.kwargs.get("city_uid")
        state = get_object_or_404(State, pk=state_uid)
        city = get_object_or_404(City, pk=city_uid)
        queryset = City.objects.filter(state=state, parent_city=city)
        return queryset

    # @method_decorator(network_edit_required)
    def dispatch(self, request, *args, **kwargs):
        return super(CityNeighbourhood, self).dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super(CityNeighbourhood, self).get_context_data(**kwargs)

        country_uid = self.kwargs.get("country_uid")
        country = get_object_or_404(Country, pk=country_uid)
        state_uid = self.kwargs.get("state_uid")
        city_uid = self.kwargs.get("city_uid")
        state = get_object_or_404(State, pk=state_uid)
        city = get_object_or_404(City, pk=city_uid)
        context.update({"state": state, "country": country, "parent_city": city})
        return context


@csrf_protect
def remove_neighbourhood(request):
    """Remove neighbourhood/city/state from city/state/country respectively."""
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "neighbourhood":
            city_uid = request.POST.get("city_uid")
            parent_city = request.POST.get("parent_city")
            city = get_object_or_404(City, pk=city_uid)
            if str(city.parent_city.uid) == parent_city:
                city.parent_city = None
                city.save()
                return JsonResponse({"success": True})
            return JsonResponse({"success": False})
        elif action == "city":
            city_uid = request.POST.get("city_uid")
            state_uid = request.POST.get("state_uid")
            city = get_object_or_404(City, pk=city_uid)
            if str(city.state.uid) == state_uid:
                city.state = None
                city.save()
                return JsonResponse({"success": True})
            return JsonResponse({"success": False})


@csrf_protect
def fetch_cities_openstreet(request):
    """Fetch neighbourhood/city/state from openstreet api."""
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "state":
            state_uid = request.POST.get("state_uid")
            state = get_object_or_404(State, pk=state_uid)
            state.is_fetching = True
            state.fetched = False
            state.save()
            get_state_cities(state)

        elif action == "city":
            city_uid = request.POST.get("city_uid")
            city = get_object_or_404(City, pk=city_uid)
            city.is_fetching = True
            city.fetched = False
            city.save()
            get_nearby_cities(city)
        return JsonResponse({"success": True})


class CityCreateView(CreateView):
    """docstring for CityCreateView"""

    form_class = CityForm
    template_name = "add_city.html"

    def get_success_url(self):
        context = self.get_context_data()
        parent_city = context.get("parent_city")
        if parent_city:
            return reverse(
                "city-neighbourhood",
                kwargs={
                    "state_uid": context["state"].uid,
                    "country_uid": context["country"].uid,
                    "city_uid": parent_city.uid,
                },
            )
        return reverse(
            "state-neighbourhood",
            kwargs={
                "state_uid": context["state"].uid,
                "country_uid": context["country"].uid,
            },
        )

    def get_context_data(self, **kwargs):
        context = super(CityCreateView, self).get_context_data(**kwargs)
        country_uid = self.kwargs.get("country_uid")
        state_uid = self.kwargs.get("state_uid")
        city_uid = self.kwargs.get("city_uid")
        country = get_object_or_404(Country, pk=country_uid)
        state = get_object_or_404(State, pk=state_uid)
        if city_uid:
            city = get_object_or_404(City, pk=city_uid)
            context.update({"parent_city": city})
        context.update(
            {
                "state": state,
                "country": country,
            }
        )
        return context

    def form_valid(self, form):
        context = self.get_context_data()
        if context.get("parent_city"):
            form.instance.parent_city = context["parent_city"]
        form.instance.country = context["country"]
        form.instance.state = context["state"]
        if form.cleaned_data.get("latitude") and form.cleaned_data["longitude"]:
            lat = form.cleaned_data["latitude"]
            lon = form.cleaned_data["longitude"]
            form.instance.point = Point(float(lat), float(lon))
        source, created = GeoDataSource.objects.get_or_create(name="system user")
        form.instance.source = source
        form.instance.save()
        form.save()
        return super(CityCreateView, self).form_valid(form)


@csrf_protect
def add_neighbourhood(request):
    if request.method == "GET":
        name = request.GET.get("name")
        country_uid = request.GET.get("country_uid")
        if country_uid:
            country = get_object_or_404(Country, pk=country_uid)
            queryset = (
                City.objects.filter(country__uid=country.uid)
                .filter(Q(name_en__icontains=name) | Q(name__icontains=name))
                .values(
                    "name", "state__name", "country__name", "uid", "parent_city__name"
                )
            )
        else:
            queryset = City.objects.filter(
                Q(name_en__icontains=name) | Q(name__icontains=name)
            ).values("name", "state__name", "country__name", "uid", "parent_city__name")
        return JsonResponse({"success": True, "result": list(queryset)})

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "neighbourhood":
            city_uid = request.POST.get("city_uid")
            parent_city_uid = request.POST.get("parent_city")
            city = get_object_or_404(City, pk=city_uid)
            parent_city = get_object_or_404(City, pk=parent_city_uid)
            city.parent_city = parent_city
            city.save()
            return JsonResponse({"success": True})
        return JsonResponse({"success": False})


class NeighbourhoodListView(BaseView):

    serializer_class = CitySerializer

    def parse_point(self, string):
        """Parse a latitude,longitude pair"""
        try:
            latitude, longitude = string.split(",")
            latitude, longitude = (float(latitude), float(longitude))
            return Point(longitude, latitude, srid=4326)
        except:
            raise ErrorBadRequest("Invalid near parameter")

    def filter_results(self, queryset):
        params = self.request.GET

        # Fulltext filter
        query = params.get("query", "")
        queryset = queryset.name_fulltext(query) | queryset.filter(
            name__icontains=query
        )

        return queryset

    def search(self, city):
        """
        Search Cities in the database using the data sent through request.GET
        """
        queryset = None
        point = None

        params = self.request.GET
        query = params.get("query", None)
        near = params.get("near", None)
        use_distance = False
        if near and not query:
            try:
                point = self.parse_point(near)
                use_distance = True
                country = Country.objects.filter(poly__contains=point).first()
                if country:
                    queryset = City.objects.filter(
                        verified=True, country=country, parent_city=city
                    )
            except:
                raise ErrorBadRequest(_("Invalid near parameter"))

        if not queryset:
            queryset = City.objects.filter(verified=True, parent_city=city)

        # Apply filters and request
        queryset = self.filter_results(queryset)

        # Filter by distance
        if use_distance:
            queryset = queryset.order_by(-GeometryDistance("point", point))
            # queryset.values_list('name', 'distance')
        else:
            queryset.values_list("name")
        queryset = queryset.only("name")  # [0:20]  # Only show the closest 10

        return queryset

    def get(self, request, city_uid):
        city = get_object_or_404(City, pk=city_uid)
        try:
            result = self.search(city)
            return self.paginate(result)
        except ParseError as e:
            raise ErrorBadRequest(e.message)


class TimezoneListView(BaseView):
    """
    Reterives the supported languages for country with the given country code.

    url: alpha/geo/timezones/
    """

    serializer_class = TimezoneSerializer

    def get(self, request):
        queryset = Timezone.objects.all().order_by("name")
        params = self.request.GET

        # Fulltext filter
        query = params.get("query", "")
        if query:
            queryset = queryset.filter(name__icontains=query)
        return self.paginate(queryset)


class LanguageListView(BaseView):
    """Endpoint to list all globally supported languages in database."""

    def get(self, request):
        languages = Locale.objects.filter(support=True).values("lcid", "name")
        return Response({"languages": list(languages)}, status=status.HTTP_200_OK)