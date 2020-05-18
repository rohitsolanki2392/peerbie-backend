
# from django_replicated.settings import *

# MEDIA_ROOT = '/home/WORKSPACE/peerbie-backend/uploads/'
# MEDIA_URL = 'http://mediadev.andoneapp.com/'
# STATIC_URL = 'http://mediadev.andoneapp.com/static/'
# WEB_HOST_NAME = 'http://dev.andoneapp.com/'
# ADMIN_MEDIA_PREFIX = 'http://mediadev.andoneapp.com/admin/'

MEDIA_ROOT = '/home/kishore/Projects/peerbie_upgrade/uploads/'
MEDIA_URL = 'http://127.0.0.1:8000/'
STATIC_URL = '/home/kishore/Projects/peerbie_upgrade/static/'
ADMIN_MEDIA_PREFIX = '/home/kishore/Projects/peerbie_upgrade/static/admin/'


STATIC_URL = os.path.join(BASE_DIR, 'static/')
STATIC_ROOT = STATIC_URL

STATICFILES_DIRS = (
    os.path.join(BASE_DIR, 'static'),
)

# Uploads
UPLOADS_URL = MEDIA_URL + 'uploads/'

# Thumbnails
THUMBNAIL_MEDIA_ROOT = MEDIA_ROOT + 'thumbnails/'
THUMBNAIL_MEDIA_URL = UPLOADS_URL + 'thumbnails/'
THUMBNAIL_SIZES = [112, 120]

DATABASES = {
    'default': {
        'ENGINE': 'django.contrib.gis.db.backends.postgis',
        'NAME': 'peerbie_new',
        'USER': 'peerbie_new',                      # Not used with sqlite3.
        'PASSWORD': 'peerbie_new',                  # Not used with sqlite3.
        'HOST': 'localhost',
        'PORT': '5432',
    },
}

# REPLICATED_DATABASE_SLAVES = ['proxy_slave']
# DATABASE_ROUTERS = ['utils.router.ReplicationRouter']
# REPLICATED_DATABASE_DOWNTIME = 20

ADMINS = (
    ('Anoop PS', 'anoopforwork@gmail.com'),
)

MANAGERS = ADMINS
#
INTERNAL_IPS = ('127.0.0.1')

DEBUG = False
TEMPLATE_DEBUG = DEBUG

INSTALLED_APPS += ('django_extensions',)

# MIDDLEWARE += ('django_replicated.middleware.ReplicationMiddleware',)

if DEBUG:
    INSTALLED_APPS += (
        'debug_toolbar',
    )
    MIDDLEWARE += ('debug_toolbar.middleware.DebugToolbarMiddleware', )
    # MIDDLEWARE += ('utils.middleware.debug.LoggingDebugger', )
    DEBUG_TOOLBAR_CONFIG = {
        'INTERCEPT_REDIRECTS': False,
        'debug_toolbar.middleware.show_toolbar': lambda request: True,
    }


LOGGING['handlers']['logfile'] = {
    'level': 'DEBUG',
    'class': 'logging.handlers.RotatingFileHandler',
    'filename': '/home/kishore/logs/api.log',
    'maxBytes': 5242880,
    'backupCount': 10,
    'formatter': 'verbose',
}
LOGGING['handlers']['sql_logfile'] = {
    'level': 'DEBUG',
    'class': 'logging.handlers.RotatingFileHandler',
    'filename': '/home/kishore/logs/api_sql.log',
    'maxBytes': 200 * 1024,
    'backupCount': 10,
    'formatter': 'verbose',
}


LOGGING['loggers']['search']['handlers'] = ['logfile']
LOGGING['loggers']['thirdparties']['level'] = 'INFO'
LOGGING['loggers']['caching']['level'] = 'DEBUG'

IMPORT_EMAIL_RECIPIENTS = ['anoopforwork@gmail.com']

ACCESS_LOG_EMAIL_RECIPIENTS = ['anoopforwork@gmail.com']
ACCESS_LOG_FILE = '/home/kishore/logs/api.log'

DEFAULT_REQUEST_TIME = 2

ALLOWED_HOSTS = ['127.0.0.1', '139.162.138.25']

USE_TZ = False  # in local settings after timezone setting

DEBUG_TOOLBAR_PATCH_SETTINGS = False

TWILIO_NO = "+1234567890"
TWILIO_ACCOUNT_SID = "NULL"
TWILIO_AUTH_TOKEN = "NULL"

POINT_CONVERSION_RATE = 100

TRANSLATABLE_MODEL_MODULES = []


CSRF_COOKIE_SECURE = False

CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.memcached.MemcachedCache',
        'LOCATION': ['127.0.0.1:11211'],
    }
}


REPLICATED_VIEWS_OVERRIDES = {
    'circles-search': 'master',
}

# Session cookie
CSRF_COOKIE_DOMAIN = '*'
SESSION_COOKIE_DOMAIN = CSRF_COOKIE_DOMAIN


FAB_CONF = {
    "servers": {
        'production': ['172.104.247.81:22053', '172.104.240.52:22053', '139.162.153.6:22053', '172.104.139.92:22053'],
        'staging': ['139.162.138.25:22053', '139.162.138.61:22053', '172.104.132.96:22053'],
        'cache': ['172.104.247.81:22053', '172.104.240.52:22053', '139.162.153.6:22053', '172.104.139.92:22053'],
    },
    "prod_passwords": {'172.104.247.81': 'yp@y2TmVh%PTtFE&6bmPeerBie!1',
                       '172.104.240.52': 'yp@y2TmVh%PTtFE&6bmPeerBie!2',
                       '139.162.153.6': 'yp@y2TmVh%PTtFE&6bmPeerBie!3',
                       '172.104.139.92': 'yp@y2TmVh%PTtFE&6bmPeerBie!3'},
    "staging_passwords": {'139.162.138.25': 'yp@y2TmVh%PTtFE&6bmPeerBie!s1',
                          '139.162.138.61': 'yp@y2TmVh%PTtFE&6bmPeerBie!s2',
                          '172.104.132.96': 'yp@y2TmVh%PTtFE&6bmPeerBie!s3'},
    "prod_password": 'peerbie',
    "staging_password": 'peerbie'
}

WEBUSERNAME = "910000000000"


DATA_SELECTION_PERIOD = 24
DAILY_DIAGET_EMAIL_TIME = 16


JWT_EXPIRATION_DELTA = timedelta(seconds=2592000)

DEFAULT_FROM_EMAIL = 'noreply@peerbie.com'

ZOOM_CALLBACK_URL = 'http://localhost:4200/zoom-auth'


BROKER_URL = 'amqp://peerbie:peerbie@localhost:5672/peerbie'

MONGO_MESSAGE_URI = "mongodb://localhost/ChatAppDB"


ZOOM_CALLBACK_URL = 'http://localhost:4200/zoom-auth'
