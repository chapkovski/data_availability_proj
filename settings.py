from os import environ

SESSION_CONFIGS = [
    dict(
        name='full_study',
        display_name='Full Study',
        app_sequence=['intro', 'main', 'post_exp'],
        num_demo_participants=31,
        tick_frequency=8,
        midday_quiz_tick=20,
        fee_per_correct_answer=30,
        premium_message="You do not have access to Premium data.",
        neutral_message="You do not have access to data.",
        for_prolific=True
    ),
    dict(
        name='intro_only',
        app_sequence=['intro'],
        num_demo_participants=31,
        tick_frequency=8,
        midday_quiz_tick=20,
        fee_per_correct_answer=30,
        premium_message="You do not have access to Premium data.",
        neutral_message="You do not have access to data.",
        for_prolific=True
    ),
    dict(
        name='post_only',
        app_sequence=['post_exp'],
        num_demo_participants=31,
        tick_frequency=8,
        midday_quiz_tick=20,
        fee_per_correct_answer=30,
        premium_message="You do not have access to Premium data.",
        neutral_message="You do not have access to data.",
        for_prolific=True
    ),
    dict(
        name='main_only',
        app_sequence=['main'],
        num_demo_participants=31,
        tick_frequency=8,
        midday_quiz_tick=20,
        fee_per_correct_answer=30,
        premium_message="You do not have access to Premium data.",
        neutral_message="You do not have access to data.",
        for_prolific=True
    ),
]

ROOMS = [
    dict(
        name='main',
        display_name='Main',
    )
]
# if you set a property in SESSION_CONFIG_DEFAULTS, it will be inherited by all configs
# in SESSION_CONFIGS, except those that explicitly override it.
# the session config can be accessed from methods in your apps as self.session.config,
# e.g. self.session.config['participation_fee']

SESSION_CONFIG_DEFAULTS = dict(
    real_world_currency_per_point=0.003, participation_fee=0.00, doc="",
    prolific_base_return_url='https://app.prolific.com/submissions/complete?cc=',
    prolific_return_code=environ.get('PROLIFIC_RETURN_CODE', 'CTYQNJ0K'),
    prolific_no_id_code='NO_ID',
    fee_amount=4,
    endowment=100,
)

PARTICIPANT_FIELDS = []
SESSION_FIELDS = []

# ISO-639 code
# for example: de, fr, ja, ko, zh-hans
LANGUAGE_CODE = 'en'
POINTS_CUSTOM_NAME = 'E$'
# e.g. EUR, GBP, CNY, JPY
REAL_WORLD_CURRENCY_CODE = 'CAD'
USE_POINTS = True
POINTS_DECIMAL_PLACES=2
ADMIN_USERNAME = 'admin'
# for security, best to set admin password in an environment variable
ADMIN_PASSWORD = environ.get('OTREE_ADMIN_PASSWORD')

DEMO_PAGE_INTRO_HTML = """ """

SECRET_KEY = '7577956285392'
