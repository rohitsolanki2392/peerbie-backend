import os
import socket
import sys
from datetime import timedelta

# import sentry_sdk
from django.utils.translation import ugettext_lazy as _
from django_replicated.settings import *

# BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/3.0/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
# from sentry_sdk.integrations.celery import CeleryIntegration
# from sentry_sdk.integrations.django import DjangoIntegration
import urllib.parse
from dotenv import load_dotenv

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY", "+bu==dpe(7-@g410u0b@_5u_$m&sr$gi&ew@hi=vxne8(iq=25")

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.environ.get("DEBUG", "0") == "1"

ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost,api.peerbie.com").split(",")

hostname = socket.gethostname()
ip_address = socket.gethostbyname(hostname)
ALLOWED_HOSTS.append(ip_address)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Application definition

IS_DOCKER_ENV = os.getenv("IS_DOCKER_ENV", "0") == "1"


INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.gis",
    "django.contrib.sites",
    "social_django",
    "modeltranslation",
    "rest_framework",
    "corsheaders",
    "easy_thumbnails",
    # 'rest_framework_swagger',
    "scim",
    "api",
    "devices",
    "folders",
    # "generic",
    "generic.apps.GenericConfig",
    "geo",
    "hashtags",
    "issues",
    "manageable_apps",
    "network_settings",
    "networks",
    "notifications",
    "payments",
    "posts",
    "relationships",
    "uploads",
    "users",
    "utils",
    "reports",
    # 'django_model_changes',
    "oauth2_provider",
    "rest_framework_swagger",
    "simple_history",
    "personal_ai",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "utils.middleware.locale.RequestBasedLocaleMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "simple_history.middleware.HistoryRequestMiddleware",
]

if IS_DOCKER_ENV:
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
    STATICFILES_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"


ROOT_URLCONF = "peerbie.urls"


TEMPLATE_PATHS = [
    "templates/base",
    "templates/docs",
    "templates/overrides",
    "templates/users",
    "templates/issues",
    "templates/payments",
]

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [os.path.join(BASE_DIR, path) for path in TEMPLATE_PATHS],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
            "libraries": {
                "staticfiles": "django.templatetags.static",
            },
        },
    },
]


# Social Auth settings
AUTHENTICATION_BACKENDS = [
    "social_core.backends.saml.SAMLAuth",
    "social_core.backends.google.GoogleOAuth2",
    "social_core.backends.apple.AppleIdAuth",
    "django.contrib.auth.backends.ModelBackend",
    "users.auth.backend.CaseInsensitiveModelBackend",
]


DATABASES = {
    "default": {
        "ENGINE": "django.contrib.gis.db.backends.postgis",
        "NAME": os.getenv("DB_NAME", "peerbiedb"),
        "USER": os.getenv("DB_USER", "peerbie"),  # Not used with sqlite3.
        "PASSWORD": os.getenv("DB_PASSWORD", "qwerty"),  # Not used with sqlite3.
        "HOST": "pgbouncer",
        "PORT": os.getenv("DB_PORT", "6432"),
    },
    "reportdb": {
        "ENGINE": "django.contrib.gis.db.backends.postgis",
        "NAME": os.getenv("DB_NAME", "peerbiedb"),
        "USER": os.getenv("DB_USER", "peerbie"),  # Not used with sqlite3.
        "PASSWORD": os.getenv("DB_PASSWORD", "qwerty"),  # Not used with sqlite3.
        "HOST": "pgbouncer",
        "PORT": os.getenv("DB_PORT", "6432"),
    },
}

HAS_READ_DB = os.getenv("HAS_READ_DB", "1") == "1"
SLAVE_DB_NAME = "reportdb"

if HAS_READ_DB:

    REPLICATED_DATABASE_SLAVES = ['proxy_slave']
    DATABASE_ROUTERS = ['utils.router.ReplicationRouter']
    REPLICATED_DATABASE_DOWNTIME = 20

    DATABASES["proxy_slave"] = {
        "ENGINE": "django.contrib.gis.db.backends.postgis",
        "NAME": os.getenv("DB_NAME", "peerbiedb"),
        "USER": os.getenv("DB_USER", "peerbie"),  # Not used with sqlite3.
        "PASSWORD": os.getenv("DB_PASSWORD", "qwerty"),  # Not used with sqlite3.
        "HOST": "haproxy-service",
        "PORT": os.getenv("DB_PORT", "6432"),
    }

    DATABASES["reportdb"]["HOST"] = "haproxy-service"

    MIDDLEWARE += ('django_replicated.middleware.ReplicationMiddleware',)
    SLAVE_DB_NAME = "proxy_slave"

    
REST_FRAMEWORK = {
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.LimitOffsetPagination",
    "PAGE_SIZE": 10,
    "DATETIME_FORMAT": "%Y-%m-%d %H:%M:%S+0000",
    "DEFAULT_SCHEMA_CLASS": "rest_framework.schemas.coreapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework.authentication.SessionAuthentication",
        # 'rest_framework_simplejwt.authentication.JWTAuthentication',
        # 'oauth2_provider.contrib.rest_framework.OAuth2Authentication',
        "peerbie.authentication.CustomTokenAuthentication",
    ),
    "DEFAULT_RENDERER_CLASSES": (
        "djangorestframework_camel_case.render.CamelCaseJSONRenderer",
        "djangorestframework_camel_case.render.CamelCaseBrowsableAPIRenderer",
        # Any other renders
    ),
    "DEFAULT_PARSER_CLASSES": (
        # If you use MultiPartFormParser or FormParser, we also have a camel case version
        "djangorestframework_camel_case.parser.CamelCaseFormParser",
        "djangorestframework_camel_case.parser.CamelCaseMultiPartParser",
        "djangorestframework_camel_case.parser.CamelCaseJSONParser",
        # Any other parsers
    ),
    "JSON_UNDERSCOREIZE": {
        "no_underscore_before_number": True,
    },
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=168),
    "REFRESH_TOKEN_LIFETIME": timedelta(hours=8760),
    "AUTH_HEADER_TYPES": ("Bearer",),
}


SWAGGER_SETTINGS = {
    "SECURITY_DEFINITIONS": {"api_key": {"type": "apiKey", "in": "header", "name": "Authorization"}},
    "LOGIN_URL": "/accounts/login/",
    "LOGOUT_URL": "/accounts/logout/",
}

# Authentication/Login configuration
AUTH_PROFILE_MODULE = "users.Profile"

# A sample logging configuration. The only tangible logging
# performed by this configuration is to send an email to
# the site admins on every HTTP 500 error.
# See http://docs.djangoproject.com/en/dev/topics/logging for
# more details on how to customize your logging configuration.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {"format": "%(levelname)s %(asctime)s %(module)s %(message)s"},
        "simple": {"format": "%(levelname)s %(message)s"},
    },
    "handlers": {
        "mail_admins": {
            "level": "ERROR",
            "class": "django.utils.log.AdminEmailHandler",
        },
        "console": {
            "level": "DEBUG",
            "class": "logging.StreamHandler",
            "stream": sys.stdout,
            "formatter": "verbose",
        },
        # Override with a proper FileHandler configuration
        "logfile": {
            "level": "DEBUG",
            "class": "logging.NullHandler",
            "formatter": "verbose",
        },
    },
    "loggers": {
        "debug": {
            "handlers": ["logfile", "console"],
            "level": "DEBUG",
        },
        "django.request": {
            "handlers": ["mail_admins"],
            "level": "ERROR",
            "propagate": True,
        },
        "important": {
            "handlers": ["mail_admins", "logfile"],
            "level": "ERROR",
        },
        "search": {
            "handlers": ["logfile", "console"],
            "level": "DEBUG",
        },
        "fileio": {
            "handlers": ["logfile", "console"],
            "level": "DEBUG",
        },
        "caching": {
            "handlers": ["logfile", "console"],
            "level": "DEBUG",
        },
        "admin": {
            "handlers": ["logfile", "console"],
            "level": "INFO",
        },
        "thirdparties": {
            "handlers": ["logfile", "console"],
            "level": "WARNING",
        },
        "commands": {
            "handlers": ["logfile", "console"],
            "level": "INFO",
        },
        "payments": {
            "handlers": ["logfile", "console"],
            "level": "DEBUG",
        },
        "caching": {
            "handlers": ["logfile", "console"],
            "level": "ERROR",
        },
    },
}

XDOMAIN_ALLOW_HEADERS = ["content-type", "X-Access-Level", "Authorization"]

# Session cookie
CSRF_COOKIE_DOMAIN = os.getenv("CSRF_COOKIE_DOMAIN", ".peerbie.com")
SESSION_COOKIE_DOMAIN = CSRF_COOKIE_DOMAIN

CSRF_TRUSTED_ORIGINS = [CSRF_COOKIE_DOMAIN]


# Cache settings

if not IS_DOCKER_ENV:
    CACHES = {
        "default": {
            "BACKEND": os.getenv("CACHE_BACKEND", "django.core.cache.backends.memcached.MemcachedCache"),
            "LOCATION": [os.getenv("CACHE_LOC", "127.0.0.1:11211")],
        }
    }

else:
    CACHES = {
        "default": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": os.getenv("REDIS_CACHE_LOC", "redis://peerbie-redis:6379/1"),
            "OPTIONS": {
                'CLIENT_CLASS': 'django_redis.client.DefaultClient',
                'CONNECTION_POOL_CLASS': 'redis.ConnectionPool',
                'CONNECTION_POOL_CLASS_KWARGS': {
                    'max_connections': 100,  # Max number of connections in the pool
                },
            },
        }
    }

# Set file permissions for uploads
FILE_UPLOAD_PERMISSIONS = 0o644

# Disable automatic slash appending as it wreaks havoc with API calls and AJAX forms
APPEND_SLASH = False

DEFAULT_FROM_EMAIL = "noreply@peerbie.com"

# New in Django 1.4
EMAILS_ENABLED = True

LANGUAGES = (
    ("en", _("English")),
    ("tr", _("Turkish")),
    ("hi", _("Hindi")),
    ("ja", _("Japanese")),
)

MODELTRANSLATION_FALLBACK_LANGUAGES = (
    "en",
    "tr",
)

LOCALE_PATHS = (os.path.join(BASE_DIR, "locale"),)

# Geo
GEO_CACHE_PATH = os.path.expanduser("~/.peerbie-geonames-cache/")
GEO_DUMP_URL = "http://download.geonames.org/export/dump/"
GEO_POSTCODE_URL = "http://download.geonames.org/export/zip/"
GEO_CA_POSTCODE_URL = "http://geocoder.ca/onetimedownload/"

# Used to get location from ipaddress
GEOIP_PATH = os.path.join(BASE_DIR, "GeoLite2")
GEOIP_CITY = os.path.join(GEOIP_PATH, "GeoLite2-City.mmdb")

GEONAMES_USERNAME = "peerbie"

LOGIN_ALERT_ENABLED = False


# JWT_REFRESH_EXPIRATION_DELTA = 86400
# JWT_EXPIRATION_DELTA = timedelta(seconds=86400)

TOKEN_EXPIRED_AFTER_SECONDS = 86400
JWT_AUTH = {
    "JWT_REFRESH_EXPIRATION_DELTA": timedelta(days=7),
    "JWT_EXPIRATION_DELTA": timedelta(days=30),
}


# Account checks
ACCOUNTS_RECEIVABLE_FEE = 0.15  # percentage

# Device Records clean up days
DEVICE_RECORDS_DELETE_DAYS = 90


# Daily Digest Email settings
DATA_SELECTION_PERIOD = 24
DAILY_DIAGET_EMAIL_TIME = 16
DAILY_DIAGET_EMAIL_CONTENT_LIMIT = 5

WSGI_APPLICATION = "peerbie.wsgi.application"


# Database
# https://docs.djangoproject.com/en/3.0/ref/settings/#databases


# Password validation
# https://docs.djangoproject.com/en/3.0/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

# PASSWORD_HASHERS = [
#     'django.contrib.auth.hashers.PBKDF2PasswordHasher',
#     'django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher',
# ]

# Internationalization
# https://docs.djangoproject.com/en/3.0/topics/i18n/

LANGUAGE_CODE = "en-us"

DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S+0000"


TIME_ZONE = "UTC"

USE_I18N = True

USE_L10N = True

USE_TZ = False


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/3.0/howto/static-files/

STATIC_URL = "/static/"

# URL prefix for admin static files -- CSS, JavaScript and images.
# Make sure to use a trailing slash.
# Examples: "http://foo.com/static/admin/", "/static/admin/".
ADMIN_MEDIA_PREFIX = "/static/admin/"

# Additional locations of static files
STATICFILES_PATHS = ("static",)

STATICFILES_DIRS = [os.path.join(BASE_DIR, "static-assets")]

# List of finder classes that know how to find static files in
# various locations.
STATICFILES_FINDERS = (
    "django.contrib.staticfiles.finders.FileSystemFinder",
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
    # 'django.contrib.staticfiles.finders.DefaultStorageFinder',
)


# Registration
ACCOUNT_ACTIVATION_DAYS = 2

# API
CURRENT_API_VERSION = "alpha"
API_DEFAULT_LIMIT = 10
API_MAX_LIMIT = 100

ZOOM_CALLBACK_URL = os.getenv("ZOOM_CALLBACK_URL", "https://my.peerbie.com/zoom-auth")


# Define the values as miles
DEFAULT_MAX_RADIUS_MI = 25
DEFAULT_RADIUS_MI = 10

# This is to control the distance for Flash/Free Notifications
DEFAULT_RELEVANCE_RADIUS_MI = 4

# Used to detect if users are within a proximity of stores to log walk-ins
DEFAULT_NEARBY_DISTANCE_M = 150

# Used to deduplicate device records to the last recorded distance
DEVICE_RECORD_LOCATION_DISTANCE_M = 100

DEFAULT_MESSAGE_RADIUS_MI = 15


CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "amqp://peerbie:peerbie@localhost:5672/peerbie")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"


# IMPORTANT: for now we don't need to consume results, but one day we might
CELERY_IGNORE_RESULTS = True

SITE_ID = 1

PAYMENTS_DEFAULT_VOUCHER_REFUND_DAYS = 7

CORS_ORIGIN_ALLOW_ALL = True

SERIALIZER_VERSIONS = [1, 2, 3, 4, 5]

# Social auth saml sso settings


SOCIAL_AUTH_URL_NAMESPACE = "social"

SOCIAL_AUTH_SAML_SP_ENTITY_ID = os.getenv("SOCIAL_AUTH_SAML_SP_ENTITY_ID", "https://my.peerbie.com/network")

SOCIAL_AUTH_SAML_SP_PUBLIC_CERT = """
MIIDazCCAlOgAwIBAgIUFR1ahqkn8e/9GPJPiTi/km2Rb5cwDQYJKoZIhvcNAQEL
BQAwRTELMAkGA1UEBhMCVVMxFDASBgNVBAoMC1BlZXJiaWUgSW5jMSAwHgYJKoZI
hvcNAQkBFhFoZWxsb0BwZWVyYmllLmNvbTAeFw0yMTA4MDcxNjEyMDhaFw0zMTA4
MDcxNjEyMDhaMEUxCzAJBgNVBAYTAlVTMRQwEgYDVQQKDAtQZWVyYmllIEluYzEg
MB4GCSqGSIb3DQEJARYRaGVsbG9AcGVlcmJpZS5jb20wggEiMA0GCSqGSIb3DQEB
AQUAA4IBDwAwggEKAoIBAQDLaCxlhC8wYadZxOQwnjASZgilK4b8ksMQfd/vrvlE
V/7YnIYSc+1ZYvsEChIzMwzWILTq7+x/dGZSPoOZoTiSSpdVwToDuUThbYXTXfYB
B/NLzMF6pnkf66Xb8etMcPh1S3r/XkxOxFbLy2YdPWcyj/9k6WPBFu6lrGLaMXZm
5B8WAUoIKrykAJzl9moEwMyNT/FNGeYXUP980TRg8iElfCsGfxoMPzOxbt9tD9oH
rp6pV8iS6ilOgs4hyjVIgXOHfax9BXl8CXo8cpppI0FKd82HvvoPWPQ+f/sB/7Nx
GO5Rh7D3+fmVLegAkOrMY3OupF4kKDjDOLkaVUmKoOWtAgMBAAGjUzBRMB0GA1Ud
DgQWBBRQv14senDn6CL7hmdsgVEFse9gUDAfBgNVHSMEGDAWgBRQv14senDn6CL7
hmdsgVEFse9gUDAPBgNVHRMBAf8EBTADAQH/MA0GCSqGSIb3DQEBCwUAA4IBAQBT
YHymX1hMsNxskkn0zW9Bc1FoJ8SjR0oXpgdPa6XlF+idHM3rl6QosxUwah+5jm/K
R48ZDmqXEIRTBSLQ6iHXKMv9OulrgrdkDkU5XNla+fsu/iYG5zY6GrjDHzaKVvf8
02xJEbGgqW81kzI6FiSIroDD3cPPChHGH7aa0xg2QG3cisTTVktYrXDHvZLxUwP2
+SjRgVUJVvCFYwXRQE1RmMHNL7qJxUYfHop56LPp+5lw9tdkhOWX3sOYvDfI7nlC
RGu7mlAbCDiBm/1oXoVzlHmUeRBHhjer54LFCGCRdxY4y6nvW7uQyQCr45fq4ApP
zhuL8q2E+HNMg2wuTdCH
"""

SOCIAL_AUTH_SAML_SP_PRIVATE_KEY = """
MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQDLaCxlhC8wYadZ
xOQwnjASZgilK4b8ksMQfd/vrvlEV/7YnIYSc+1ZYvsEChIzMwzWILTq7+x/dGZS
PoOZoTiSSpdVwToDuUThbYXTXfYBB/NLzMF6pnkf66Xb8etMcPh1S3r/XkxOxFbL
y2YdPWcyj/9k6WPBFu6lrGLaMXZm5B8WAUoIKrykAJzl9moEwMyNT/FNGeYXUP98
0TRg8iElfCsGfxoMPzOxbt9tD9oHrp6pV8iS6ilOgs4hyjVIgXOHfax9BXl8CXo8
cpppI0FKd82HvvoPWPQ+f/sB/7NxGO5Rh7D3+fmVLegAkOrMY3OupF4kKDjDOLka
VUmKoOWtAgMBAAECggEAX8oUNk50ppUmaWkGiTrFqrRwV9BSxnka8ZZFsis1ahEC
i+HSZbhASzsIuRNBFOlynxhR+t24AyG+2fZkpSG+cW49LH5NotlJ7dtVDYAPTNcA
pW6souTo37ZqqlSYGayN5TcBmmc/Ckz+DwUfdp+nDLGxdUVP2+u/wTeYaeanOrZW
K0P+T/IO/iWlgJrW6LU6qS4uEoSyB1xf2tatR99fAfKbVJiqYidwTVH9Qwiiw5oU
RZKxzqqCHybNPi4SgqMRI76tLS4z4REHkntjmeQudPSzILlHbyTch6Z+EKl1n8bU
pdIwwBfeJLiP6XHeIczazR2o5Q5m5vFjFFFefi/bJQKBgQDuAQjWE7IZtDVbM05l
Yb9NykRoR2SCo6iXFtxREZSfhrGxYDYRXPQuUn2P91eQleTQkW3/UurHXPzpWiTH
WxkG4gtvkowu0Q7QBH0M+0np2uhmDS4twsO2Y9uu9v25UWpOGmdKDLdsVWR51g6p
YW3IDlceP+XY6RwT/ZQQHE3z4wKBgQDayXQ69ELDRI+LvAbKEkuDosNpGTHc4tQi
wybUV385sbCCqgr29d2zeIVoZuGng1D8NOdPp5iWfksbD4iw1cNenPh2uzcy5roP
cXEihB9DXqVcEeygqlgUPDZgtDDZIBn0vc8vBLx5UgNFwQ0yFWhyoiXMvyVvOkDt
B662S4qVLwKBgHj7qaQ4ytXqFx1PDVDXyUkfwnpHoD4QN0jmZAQJrcUR0Q3bXGCj
IbTSVeVy0945c+DZrFKXsaS6Dg4Itp1oH2ayTSHgGsZJmv/+6BpLOp1Xm78UgB7e
3GHAjRF5mCw1yJX/MfYgVLULC1Irj7RmREnnkD1eOdZzWMSIqFUwLigFAoGBAMhZ
XnR2JYUHDaRaRKVa54fdzrA5gC3UEYrbxn0AuuKsUwT0jiHkuGaW4SPfwphRaiHq
mD+bK+H0OPbI3NWCiuvjNqwTeNLF8nAd5ApFjxN0YlzTlSrzksDE+s7Hc0wBV4OF
JWrbHXTDo3eG93x7mjAPSCociD04zSfBtz38IyXFAoGAON57is3MwXoKzEfQbguo
NZma8VqkVOWpqBJlj71JIKObzVzP0wA9z5i1OcVdU+nYJV36FxGVGbuJV0srx+9A
UfHzBZuUAjDQq0U/rcnrQwaycVUUjUI24lusgLiz6znV0IPYPTolmbTRbKoLxVOZ
jARv0X8/87tz/Bgp943kuyg="""


SOCIAL_AUTH_SAML_ORG_INFO = {
    "en-US": {
        "name": "Peerbie Inc",
        "displayname": "Peerbie Inc.",
        "url": "https://peerbie.com",
    }
}

SOCIAL_AUTH_SAML_TECHNICAL_CONTACT = {
    "givenName": "Peerbie Inc",
    "emailAddress": "hello@peerbie.com",
}

SOCIAL_AUTH_SAML_SUPPORT_CONTACT = {
    "givenName": "Peerbie Support",
    "emailAddress": "hello@peerbie.com",
}


SOCIAL_AUTH_SAML_SECURITY_CONFIG = {"wantAttributeStatement": False}


SOCIAL_AUTH_LOGIN_REDIRECT_URL = os.getenv("SOCIAL_AUTH_LOGIN_REDIRECT_URL", "https://my.peerbie.com/")

SOCIAL_AUTH_STRATEGY = "utils.strategy.JWTDjangoStrategy"

BASE_URL = os.getenv("BASE_URL", "https://api.peerbie.com")

WEB_URL = os.getenv("WEB_URL", "https://my.peerbie.com")


ADMIN_HEADER = os.getenv("ADMIN_HEADER", "Peerbie Administration")
ADMIN_TITTLE = os.getenv("ADMIN_TITTLE", "Peerbie")
ADMIN_INDEX_TITTLE = os.getenv("ADMIN_INDEX_TITTLE", "Peerbie Site Management")

# Overriding pipeline to skip user auto registration


SOCIAL_AUTH_PIPELINE = (
    "social_core.pipeline.social_auth.social_details",
    "social_core.pipeline.social_auth.social_uid",
    "social_core.pipeline.social_auth.auth_allowed",
    "peerbie.pipeline.load_user",
    "social_core.pipeline.social_auth.social_user",
    "social_core.pipeline.social_auth.associate_user",
    "social_core.pipeline.social_auth.load_extra_data",
    "social_core.pipeline.user.user_details",
)

# pipeline specific to google signup

SOCIAL_AUTH_GOOGLE_OAUTH2_PIPELINE = (
    "social_core.pipeline.social_auth.social_details",
    "social_core.pipeline.social_auth.social_uid",
    "social_core.pipeline.social_auth.auth_allowed",
    "peerbie.pipeline.load_user",
    "social_core.pipeline.social_auth.associate_by_email",
    "social_core.pipeline.user.create_user",
    "peerbie.pipeline.social_user",
    "social_core.pipeline.social_auth.associate_user",
    "social_core.pipeline.social_auth.load_extra_data",
    "social_core.pipeline.user.user_details",
    "peerbie.pipeline.save_avatar",
)

SOCIAL_AUTH_APPLE_ID_PIPELINE = (
    "social_core.pipeline.social_auth.social_details",
    "social_core.pipeline.social_auth.social_uid",
    "social_core.pipeline.social_auth.auth_allowed",
    "peerbie.pipeline.load_user",
    "social_core.pipeline.social_auth.associate_by_email",
    "social_core.pipeline.user.create_user",
    "peerbie.pipeline.social_user",
    "social_core.pipeline.social_auth.associate_user",
    "social_core.pipeline.social_auth.load_extra_data",
    "social_core.pipeline.user.user_details",
    # 'peerbie.pipeline.save_avatar',
)

SOCIAL_AUTH_LOGIN_ERROR_URL = os.getenv("SOCIAL_AUTH_LOGIN_ERROR_URL", "https://my.peerbie.com/authentication/error")
LOGIN_ERROR_URL = SOCIAL_AUTH_LOGIN_ERROR_URL

# SCIM

SCIM_SERVICE_PROVIDER = {
    "USER_ADAPTER": "users.adapters.SCIMUser",
    "SERVICE_PROVIDER_CONFIG_MODEL": "scim.models.SCIMServiceProviderConfig",
    "SCHEMAS_GETTER": "scim.schemas.default_schemas_getter",
    "DOCUMENTATION_URI": None,
    "SCHEME": "https",
    # use default value, this will be overridden by value returned by BASE_LOCATION_GETTER
    "NETLOC": "api.peerbie.com",
}


OAUTH2_PROVIDER = {
    "ACCESS_TOKEN_EXPIRE_SECONDS": 15780000,  # Six months
    "ROTATE_REFRESH_TOKEN": False,
    "OAUTH2_PROVIDER_REFRESH_TOKEN_MODEL": "oauth2_provider.RefreshToken",
}

OAUTH2_PROVIDER_REFRESH_TOKEN_MODEL = "oauth2_provider.RefreshToken"


# sentry_sdk.init(
#    dsn="https://ac1feaa55ca34272a2a3296cb7a0c37b@o1336537.ingest.sentry.io/6605540",
#    environment='staging',
#    integrations=[DjangoIntegration(), CeleryIntegration()]
# )

FILE_UPLOAD_MAX_MEMORY_SIZE = 41943040

SECURE_SSL_REDIRECT = os.getenv("SECURE_SSL_REDIRECT", "0") == "1"
SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "0") == "1"
CSRF_COOKIE_SECURE = os.getenv("CSRF_COOKIE_SECURE", "0") == "1"

HASH_SECRET_KEY = "peerbie"


DEFAULT_AUTO_FIELD = "django.db.models.AutoField"


EXCEPTION_URL_NAMES = [
    "role-details",
    "get_user_network_engagement_report",
    "get-networks-referals",
    "get-networks-engagements",
    "networks-departments",
    "user-networks-root",
    "list-members",
]

MONGO_USER = os.getenv("MONGO_USER")
MONGO_PWD = os.getenv("MONGO_PWD", "test")
MONGO_HOST = os.getenv("MONGO_HOST")
MONGO_PASS = urllib.parse.quote(MONGO_PWD)
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME")

MONGO_MESSAGE_URI = f"mongodb://{MONGO_USER}:{MONGO_PASS}@{MONGO_HOST}/{MONGO_DB_NAME}"


IMPORT_EMAIL_RECIPIENTS = [os.getenv("IMPORT_EMAIL_RECIPIENTS", "test@peerbie.com")]

ACCESS_LOG_EMAIL_RECIPIENTS = [os.getenv("ACCESS_LOG_EMAIL_RECIPIENTS", "test@peerbie.com")]
ACCESS_LOG_FILE = os.getenv("ACCESS_LOG_FILE", "api.log")

REPLICATED_VIEWS_OVERRIDES = {
    "networks-search": "master",
    #'circle-messages-root': 'master',
    #'user-messages-root': 'master',
    #'user-posts': 'master',
    #'network-posts': 'master',
    "django.contrib.admin.options.delete_view": "master",
    "/admin/*": "master",
    "payment_validate": "master",
    "subscriptions": "master",
    "user_transactions": "master",
    #'user-networks-root': 'master',
    "role-details": "master",
    #'networks-detail': 'master',
    "/staff/*": "master",
    "stripe_customer": "master",
    "email-verification": "master",
    "/complete/google-oauth2/": "master",
}

WEBUSERNAME = "910000000000"
JWT_EXPIRATION_DELTA = timedelta(seconds=int(os.getenv("JWT_EXPIRATION_DELTA", "2592000")))

STATIC_ROOT = os.getenv("STATIC_ROOT", os.path.join(BASE_DIR, ".collected_static"))

USE_X_FORWARDED_HOST = True
USE_X_FORWARDED_PORT = True

INTERNAL_IPS = os.getenv("INTERNAL_IPS", "127.0.0.1").split(",")


MEDIA_ROOT = os.path.join(BASE_DIR, "uploads")

MEDIA_URL = os.getenv("MEDIA_URL", "https://media.peerbie.com/")
IS_DOCKER_ENV = os.getenv("IS_DOCKER_ENV", "1") == "1"

if IS_DOCKER_ENV:
    DEFAULT_FILE_STORAGE = os.getenv("DEFAULT_FILE_STORAGE", "utils.datastructures.gcp_storage.GCPStorage")
    GS_BUCKET_NAME = os.environ.get("BUCKET_NAME", "media1.peerbie.com")
    UPLOADS_URL = MEDIA_URL
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    THUMBNAIL_DEFAULT_STORAGE = os.getenv("DEFAULT_FILE_STORAGE", "utils.datastructures.gcp_storage.GCPStorage")
    GS_CREDENTIALS = os.environ.get("GS_CREDENTIALS")
    THUMBNAIL_BASEDIR = 'thumbnails'
    
THUMBNAIL_SIZES = [112, 120]
THUMBNAIL_MEDIA_ROOT = ""


ADMINS = [
    ("Anoop PS", "psforwork2021@gmail.com"), 
    ("Kishore", "kishorekdty@gmail.com"), 
    ("Rohit", "rohit01prajapat@gmail.com")
]

MANAGERS = ADMINS


if DEBUG:
    USE_TZ = False  # in local settings after timezone setting
ALBATO_WEBHOOK_URL = "https://h.albato.com/h/20043/IFDLNJda6KRDnaRYZGJIpw/"

FCM_SERVER_KEY_PATH = "/home/user/peerbie-firebase-adminsdk.json"
# Personal ai API Credentials

MM_API_URL = "https://api-enterprise.personal.ai/v1/memory"
AIMS_API_URL = "https://api-enterprise.personal.ai/v1/message"
MS_API_URL = "https://api-enterprise.personal.ai/v1/message"
MSS_API_URL = "https://api-enterprise.personal.ai/v1/message/stream"
UU_API_URL = "https://api-enterprise.personal.ai/v1/upload"
UF_API_URL = "https://api-enterprise.personal.ai/v1/upload-file"
AC_API_URL = "https://api-enterprise.personal.ai/v1/instruction?cmd=chatgpt"
AG_API_URL = "https://api-enterprise.personal.ai/v1/instruction?cmd=search"
TU_API_URL = "https://api.personal.ai/v1/upload-text"
UM_API_URL = "https://api.personal.ai/v1/update-document"
GD_API_URL = "https://api.personal.ai/v1/document"

# _____________________Municipal Service API END-POINTS BUCEP__________________________
MP_BASE_URL = "https://keos.bcekmece.bel.tr/BELNET"
USERNAME = "mobil.bcekmece"
PASSWORD = "Mb142536"
# _________________________________________________________________________________


DEFAULT_CF_TEMPLATE_IDS = [
    'd7cf67d6-9212-41d8-870a-81f4df787da5', 
    '9c6a04ed-d66f-4cad-88d4-09f8d69d08ee', 
    '3242cbfa-cbc1-475b-abae-a8a8283d4411'
]

CHAT_BASE_URL = os.environ.get("CHAT_BASE_URL", "https://chat.peerbie.com")
PEEBIE_AI_API_KEY = os.environ.get("PEEBIE_AI_API_KEY", "_mkAt1oXFmCzd4JdayQpAuUkksuvErS2")


STRIPE_PUBLISHABLE_KEY = os.getenv(
    "STRIPE_PUBLISHABLE_KEY", "pk_test_RCVWkTcOu4rB5cYwa9m0EFTV00x7qlD735"
)  # test mode peer
STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "sk_test_tOBHIv9X9rXXFgY2R20UIzeD00myRvDFdG")

SERVER_EMAIL = os.environ.get("SERVER_EMAIL", "noreply@peerbie.com")

POINT_CONVERSION_RATE = 100

TRANSLATABLE_MODEL_MODULES = []
DEFAULT_REQUEST_TIME = 1


COMNITY_SMTP_PASSWORD = os.environ.get("COMNITY_SMTP_PASSWORD")
DATA_UPLOAD_MAX_NUMBER_FIELDS = int(os.getenv("DATA_UPLOAD_MAX_NUMBER_FIELDS", "20000"))

LOCAL_DEV_ENV = os.getenv("LOCAL_DEV_ENV", "0") == "1"
CAPTCHA_SECRET = os.getenv("CAPTCHA_SECRET", "")


BRAIN_REDIS_HOST = os.getenv("BRAIN_REDIS_HOST", "localhost")
BRAIN_REDIS_PORT = int(os.getenv("BRAIN_REDIS_PORT", "6379"))