
CIRCLE_TYPE_SCHOOL = 0
CIRCLE_TYPE_UNIVERSITY = 1
CIRCLE_TYPE_COMMUNITY = 2
CIRCLE_TYPE_NEIGHBOURHOOD = 3
CIRCLE_TYPE_CLUBS = 4
CIRCLE_TYPE_ENTERPRISE = 5
CIRCLE_TYPE_PUBLIC = 6
CIRCLE_TYPE_FRIENDS_FAMILY = 7
CIRCLE_TYPE_ELECTIONS = 8

CONFIGURATIONS = {
    'public': {
        'value': 6,
        'target': 'Network',
        'discovery': 'List',
        'sub_type': {},
        'multiplicity': 0,
        'volunteer': 'Public_volunteer',
    },
    'university': {
        'value': 1,
        'target': 'Domain',
        'discovery': 'Search',
        'multiplicity': 1,
        'volunteer': 'University_volunteer',
        'sub_type': {
            'COMMUNITY': {
                'value': '1.0',
                'target': None,
                'discovery': None
            },
            'ONLINE': {
                'value': '1.1',
                'target': None,
                'discovery': None
            },
            'COLLEGE': {
                'value': '1.2',
                'target': None,
                'discovery': None
            },
        }
    },
    'enterprise': {
        'value': 5,
        'target': 'CompanySearch',
        'discovery': 'Search',
        'multiplicity': 0,
        'volunteer': 'Enterprise_volunteer',
        'sub_type': {
            'CORPORATE': {
                'value': '5.0',
                'target': None,
                'discovery': None
            },
            'GOVERNMENT': {
                'value': '5.1',
                'target': None,
                'discovery': None
            },
            'NON_PROFIT': {
                'value': '5.2',
                'target': None,
                'discovery': None
            },
            'EDUCATION': {
                'value': '5.3',
                'target': None,
                'discovery': None
            },
            'SMALL_BUSINESS': {
                'value': '5.4',
                'target': None,
                'discovery': None
            },
            'ALUMNI': {
                'value': '5.5',
                'target': None,
                'discovery': None
            },
            'CUSTOMER_GROUP': {
                'value': '5.6',
                'target': None,
                'discovery': None
            },
            'MUNCIPALITY': {
                'value': '5.7',
                'target': 'City',
                'discovery': None
            },
            'RETAIL': {
                'value': '5.8',
                'target': None,
                'discovery': None
            }
        }
    },
    'neighborhood': {
        'value': 3,
        'target': 'City',
        'discovery': 'List',
        'sub_type': {},
        'multiplicity': 0,
        'volunteer': 'Neighborhood_volunteer',
    },
    'clubs': {
        'value': 4,
        'target': 'Network',
        'discovery': 'List',
        'multiplicity': 0,
        'volunteer': 'Clubs_volunteer',
        'sub_type': {
            'WAREHOUSE': {
                'value': '4.0',
                'target': None,
                'discovery': None
            },
            'HEALTH': {
                'value': '4.1',
                'target': None,
                'discovery': None
            },
            'DEVELOPMENT': {
                'value': '4.2',
                'target': None,
                'discovery': None
            },
            'SPORT_MEMBERSHIP': {
                'value': '4.3',
                'target': None,
                'discovery': None
            },
        }
    },
    'school': {
        'value': 0,
        'target': 'GoogleSearch',
        'discovery': 'Search',
        'multiplicity': 1,
        'volunteer': 'School_volunteer',
        'sub_type': {
            'HIGH_SCHOOL': {
                'value': '0.0',
                'target': None,
                'discovery': None
            },
            'MIDDLE_SCHOOL': {
                'value': '0.1',
                'target': None,
                'discovery': None
            },
            'ELEMENTARY_SCHOOL': {
                'value': '0.2',
                'target': None,
                'discovery': None
            },
            'PRE_SCHOOL': {
                'value': '0.3',
                'target': None,
                'discovery': None
            },
            'DAY_CARE': {
                'value': '0.3',
                'target': None,
                'discovery': None
            },
        }
    },
    'community': {
        'value': 2,
        'target': 'Network',
        'discovery': 'List',
        'multiplicity': 1,
        'volunteer': 'Community_volunteer',
        'sub_type': {
            'EXPATS': {
                'value': '2.0',
                'target': None,
                'discovery': None
            },
            'IMMIGRANTS': {
                'value': '2.1',
                'target': None,
                'discovery': None
            },
            'FAN_CLUBS': {
                'value': '2.2',
                'target': None,
                'discovery': None
            }
        }
    },
    'friends_family': {
        'value': 7,
        'target': None,
        'discovery': 'Search',
        'sub_type': {},
        'multiplicity': 0,
        'volunteer': 'Friends_Family_volunteer',
    },
    'elections': {
        'value': 8,
        'target': 'Network',
        'discovery': 'List',
        'sub_type': {},
        'multiplicity': 0,
        'volunteer': 'Elections_volunteer',
    }

}


FCM_KEYS = {}


DOMAINS = [
    # Default domains included
    'aol.com', 'att.net', 'comcast.net', 'facebook.com', 'gmail.com', 'gmx.com',
    'googlemail.com', 'google.com', 'hotmail.com', 'hotmail.co.uk', 'mac.com',
    'me.com', 'mail.com', 'msn.com', 'live.com', 'sbcglobal.net', 'verizon.net',
    'yahoo.com', 'yahoo.co.uk',

    # Other global domains
    'email.com', 'games.com', 'gmx.net', 'hush.com', 'hushmail.com', 'icloud.com',
    'inbox.com', 'lavabit.com', 'love.com', 'outlook.com', 'pobox.com', 'rocketmail.com',
    'safe-mail.net', 'wow.com', 'ygm.com', 'ymail.com', 'zoho.com', 'fastmail.fm',
    'yandex.com',

    # United States ISP domains
    'bellsouth.net', 'charter.net', 'comcast.net', 'cox.net', 'earthlink.net', 'juno.com',

    # British ISP domains
    'btinternet.com', 'virginmedia.com', 'blueyonder.co.uk', 'freeserve.co.uk', 'live.co.uk',
    'ntlworld.com', 'o2.co.uk', 'orange.net', 'sky.com', 'talktalk.co.uk', 'tiscali.co.uk',
    'virgin.net', 'wanadoo.co.uk', 'bt.com',

    # Domains used in Asia
    'sina.com', 'qq.com', 'naver.com', 'hanmail.net', 'daum.net', 'nate.com', 'yahoo.co.jp',
    'yahoo.co.kr', 'yahoo.co.id', 'yahoo.co.in', 'yahoo.com.sg', 'yahoo.com.ph',

    # French ISP domains
    'hotmail.fr', 'live.fr', 'laposte.net', 'yahoo.fr', 'wanadoo.fr', 'orange.fr', 'gmx.fr',
    'sfr.fr', 'neuf.fr', 'free.fr',

    # German ISP domains
    'gmx.de', 'hotmail.de', 'live.de', 'online.de', 't-online.de', 'web.de', 'yahoo.de',

    # Russian ISP domains
    'mail.ru', 'rambler.ru', 'yandex.ru', 'ya.ru', 'list.ru',

    # Belgian ISP domains
    'hotmail.be', 'live.be', 'skynet.be', 'voo.be', 'tvcablenet.be', 'telenet.be',

    # Argentinian ISP domains
    'hotmail.com.ar', 'live.com.ar', 'yahoo.com.ar', 'fibertel.com.ar', 'speedy.com.ar',
    'arnet.com.ar',

    # Domains used in Mexico
    'hotmail.com', 'gmail.com', 'yahoo.com.mx', 'live.com.mx', 'yahoo.com', 'hotmail.es',
    'live.com', 'hotmail.com.mx', 'prodigy.net.mx', 'msn.com',

    # Domains used in Brazil
    'yahoo.com.br', 'hotmail.com.br', 'outlook.com.br', 'uol.com.br', 'bol.com.br',
    'terra.com.br', 'ig.com.br', 'itelefonica.com.br', 'r7.com', 'zipmail.com.br',
    'globo.com', 'globomail.com', 'oi.com.br'
]
