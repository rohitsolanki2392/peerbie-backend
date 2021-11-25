import os
import sys
from datetime import timedelta
from django.utils.translation import ugettext_lazy as _

# BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/3.0/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = '+bu==dpe(7-@g410u0b@_5u_$m&sr$gi&ew@hi=vxne8(iq=25'

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = False

ALLOWED_HOSTS = []

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.gis',
    'django.contrib.sites',
    'modeltranslation',
    'rest_framework',
    'corsheaders',
    'easy_thumbnails',
    # 'rest_framework_swagger',
    'api',
    'devices',
    'folders',
    'generic',
    'geo',
    'hashtags',
    'issues',
    'network_settings',
    'networks',
    'notifications',
    'payments',
    'posts',
    'relationships',
    'uploads',
    'users',
    'utils',
    'reports',
    # 'django_model_changes',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'utils.middleware.locale.RequestBasedLocaleMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'peerbie.urls'


TEMPLATE_PATHS = [
    'templates/base',
    'templates/overrides',
    'templates/users',
    'templates/issues',
    'templates/payments',
]

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [os.path.join(BASE_DIR, path) for path in TEMPLATE_PATHS],

        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]


# Social Auth settings
AUTHENTICATION_BACKENDS = [
    'django.contrib.auth.backends.ModelBackend',
    'users.auth.backend.CaseInsensitiveModelBackend',
]

REST_FRAMEWORK = {
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.LimitOffsetPagination',
    'PAGE_SIZE': 10,
    'DATETIME_FORMAT': "%Y-%m-%d %H:%M:%S+0000",
    'DEFAULT_SCHEMA_CLASS': 'rest_framework.schemas.coreapi.AutoSchema',
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework.authentication.SessionAuthentication',
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_RENDERER_CLASSES': (
        'djangorestframework_camel_case.render.CamelCaseJSONRenderer',
        'djangorestframework_camel_case.render.CamelCaseBrowsableAPIRenderer',
        # Any other renders
    ),

    'DEFAULT_PARSER_CLASSES': (
        # If you use MultiPartFormParser or FormParser, we also have a camel case version
        'djangorestframework_camel_case.parser.CamelCaseFormParser',
        'djangorestframework_camel_case.parser.CamelCaseMultiPartParser',
        'djangorestframework_camel_case.parser.CamelCaseJSONParser',
        # Any other parsers
    ),

    'JSON_UNDERSCOREIZE': {
        'no_underscore_before_number': True,
    },
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(hours=24),
    'REFRESH_TOKEN_LIFETIME': timedelta(hours=8760),
    'AUTH_HEADER_TYPES': ('Bearer',),
}


SWAGGER_SETTINGS = {
    'SECURITY_DEFINITIONS': {
        'api_key': {
            'type': 'apiKey', 'in': 'header', 'name': 'Authorization'}
    },
    'LOGIN_URL': '/login/', 'LOGOUT_URL': '/logout/'}


# Authentication/Login configuration
AUTH_PROFILE_MODULE = 'users.Profile'

# A sample logging configuration. The only tangible logging
# performed by this configuration is to send an email to
# the site admins on every HTTP 500 error.
# See http://docs.djangoproject.com/en/dev/topics/logging for
# more details on how to customize your logging configuration.
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '%(levelname)s %(asctime)s %(module)s %(message)s'
        },
        'simple': {
            'format': '%(levelname)s %(message)s'
        },
    },
    'handlers': {
        'mail_admins': {
            'level': 'ERROR',
            'class': 'django.utils.log.AdminEmailHandler'
        },
        'console': {
            'level': 'DEBUG',
            'class': 'logging.StreamHandler',
            'stream': sys.stdout,
            'formatter': 'verbose',
        },
        # Override with a proper FileHandler configuration
        'logfile': {
            'level': 'DEBUG',
            'class': 'logging.NullHandler',
            'formatter': 'verbose',
        },
    },
    'loggers': {
        'debug': {
            'handlers': ['logfile', 'console'],
            'level': 'DEBUG',
        },
        'django.request': {
            'handlers': ['mail_admins'],
            'level': 'ERROR',
            'propagate': True,
        },
        'important': {
            'handlers': ['mail_admins', 'logfile'],
            'level': 'ERROR',
        },
        'search': {
            'handlers': ['logfile', 'console'],
            'level': 'DEBUG',
        },
        'fileio': {
            'handlers': ['logfile', 'console'],
            'level': 'DEBUG',
        },
        'caching': {
            'handlers': ['logfile', 'console'],
            'level': 'DEBUG',
        },
        'admin': {
            'handlers': ['logfile', 'console'],
            'level': 'INFO',
        },
        'thirdparties': {
            'handlers': ['logfile', 'console'],
            'level': 'WARNING',
        },
        'commands': {
            'handlers': ['logfile', 'console'],
            'level': 'INFO',
        },
        'payments': {
            'handlers': ['logfile', 'console'],
            'level': 'DEBUG',
        },
        'caching': {
            'handlers': ['logfile', 'console'],
            'level': 'ERROR',
        }
    }
}

XDOMAIN_ALLOW_HEADERS = ['content-type', 'X-Access-Level', 'Authorization']

# Session cookie
CSRF_COOKIE_DOMAIN = '.peerbie.com'
SESSION_COOKIE_DOMAIN = CSRF_COOKIE_DOMAIN

# Cache settings
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.memcached.MemcachedCache',
        'LOCATION': '127.0.0.1:11211',
    }
}

# Set file permissions for uploads
FILE_UPLOAD_PERMISSIONS = 0o644

# Disable automatic slash appending as it wreaks havoc with API calls and AJAX forms
APPEND_SLASH = False

DEFAULT_FROM_EMAIL = 'noreply@peerbie.com'

# New in Django 1.4
EMAILS_ENABLED = True

LANGUAGES = (
    ('en', _('English')),
    ('tr', _('Turkish')),
    ('hi', _('Hindi')),
)

MODELTRANSLATION_FALLBACK_LANGUAGES = ('en', 'tr',)

LOCALE_PATHS = (
    os.path.join(BASE_DIR, 'locale'),
)

# Geo
GEO_CACHE_PATH = os.path.expanduser('~/.peerbie-geonames-cache/')
GEO_DUMP_URL = "http://download.geonames.org/export/dump/"
GEO_POSTCODE_URL = "http://download.geonames.org/export/zip/"
GEO_CA_POSTCODE_URL = "http://geocoder.ca/onetimedownload/"

# Used to get location from ipaddress
GEOIP_PATH = os.path.join(BASE_DIR, 'GeoLite2')
GEOIP_CITY = os.path.join(GEOIP_PATH, 'GeoLite2-City.mmdb')

GEONAMES_USERNAME = 'peerbie'

LOGIN_ALERT_ENABLED = False


# JWT_REFRESH_EXPIRATION_DELTA = 86400
# JWT_EXPIRATION_DELTA = timedelta(seconds=86400)

TOKEN_EXPIRED_AFTER_SECONDS = 86400
JWT_AUTH = {
    'JWT_REFRESH_EXPIRATION_DELTA': timedelta(days=7),
    'JWT_EXPIRATION_DELTA': timedelta(days=30)
}


# Account checks
ACCOUNTS_RECEIVABLE_FEE = 0.15  # percentage

# Device Records clean up days
DEVICE_RECORDS_DELETE_DAYS = 90


# Daily Digest Email settings
DATA_SELECTION_PERIOD = 24
DAILY_DIAGET_EMAIL_TIME = 16
DAILY_DIAGET_EMAIL_CONTENT_LIMIT = 5

WSGI_APPLICATION = 'peerbie.wsgi.application'


# Database
# https://docs.djangoproject.com/en/3.0/ref/settings/#databases


# Password validation
# https://docs.djangoproject.com/en/3.0/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# PASSWORD_HASHERS = [
#     'django.contrib.auth.hashers.PBKDF2PasswordHasher',
#     'django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher',
# ]

# Internationalization
# https://docs.djangoproject.com/en/3.0/topics/i18n/

LANGUAGE_CODE = 'en-us'

DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S+0000"


TIME_ZONE = 'UTC'

USE_I18N = True

USE_L10N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/3.0/howto/static-files/

STATIC_URL = '/static/'

# URL prefix for admin static files -- CSS, JavaScript and images.
# Make sure to use a trailing slash.
# Examples: "http://foo.com/static/admin/", "/static/admin/".
ADMIN_MEDIA_PREFIX = '/static/admin/'

# Additional locations of static files
STATICFILES_PATHS = (
    "static",
)

STATICFILES_DIRS = [os.path.join(BASE_DIR, 'static-assets')]

# List of finder classes that know how to find static files in
# various locations.
STATICFILES_FINDERS = (
    'django.contrib.staticfiles.finders.FileSystemFinder',
    'django.contrib.staticfiles.finders.AppDirectoriesFinder',
    # 'django.contrib.staticfiles.finders.DefaultStorageFinder',
)


# Registration
ACCOUNT_ACTIVATION_DAYS = 2

# API
CURRENT_API_VERSION = 'alpha'
API_DEFAULT_LIMIT = 10
API_MAX_LIMIT = 100

ZOOM_CALLBACK_URL = 'https://my.peerbie.com/zoom-auth'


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


CELERY_BROKER_URL = 'amqp://peerbie:peerbie@localhost:5672/peerbie'

CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'


# IMPORTANT: for now we don't need to consume results, but one day we might
CELERY_IGNORE_RESULTS = True

SITE_ID = 1

PAYMENTS_DEFAULT_VOUCHER_REFUND_DAYS = 7

CORS_ORIGIN_ALLOW_ALL = True

SERIALIZER_VERSIONS = [1, 2, 3, 4, 5]
