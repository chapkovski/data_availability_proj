from otree.api import *
from otree.api import Page as oTreePage
import json
from pprint import pprint
import logging
import itertools
import random
from sqlalchemy import Integer, BigInteger, SmallInteger, String, Text, Boolean, Float, Numeric

from sqlalchemy.inspection import inspect

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

doc = """
Zoican, Khapko, Chapkovski: data availability and insider information experiment
"""


def process_survey_data(player, survey_results):
    # Get the SQLAlchemy mapper for the Player model
    mapper = inspect(player.__class__)

    # Iterate over each key-value pair in the survey results
    for key, value in survey_results.items():
        logger.info(f'Processing {key}: {value}')
        try:
            # Check if the column exists in the model
            if key not in mapper.columns:
                logger.warning(f'No such field: {key}')
                continue

            # Get the column object
            column = mapper.columns[key]
            column_type = column.type

            # Determine the column type and convert the value accordingly
            if isinstance(column_type, (Integer, BigInteger, SmallInteger)):
                # Handle integer fields
                if isinstance(value, int):
                    converted_value = value
                elif isinstance(value, str) and value.isdigit():
                    converted_value = int(value)
                else:
                    # Attempt to convert to integer
                    converted_value = int(value)
            elif isinstance(column_type, (String, Text)):
                # For string/text fields, ensure the value is a string
                converted_value = str(value)
            elif isinstance(column_type, Boolean):
                # Convert to boolean
                if isinstance(value, bool):
                    converted_value = value
                elif isinstance(value, str):
                    converted_value = value.lower() in ['true', '1', 'yes']
                else:
                    converted_value = bool(value)
            elif isinstance(column_type, (Float, Numeric)):
                # Handle float and numeric fields
                converted_value = float(value)

            else:
                # For other types, assign as-is or handle accordingly
                converted_value = value

            # Assign the converted value to the model instance
            setattr(player, key, converted_value)
            logger.info(f'Successfully set {key} to {converted_value}')

        except ValueError as ve:
            logger.error(f'Value error for field "{key}": {value} - {ve}')
        except Exception as e:
            logger.error(f'Error setting field "{key}": {e}')


class Page(oTreePage):
    instructions = False

    def get_context_data(self, **context):
        NUM_SURVEY_PAGES = 36
        app_name = self.__module__.split('.')[0]
        page_name = self.__class__.__name__
        if page_name != 'PostSurvey' and app_name == 'post_exp':
            index_in_pages = self._index_in_pages + NUM_SURVEY_PAGES
        else:
            index_in_pages = self._index_in_pages
        r = super().get_context_data(**context)

        if 'post_exp' in self.session.config.get('app_sequence'):
            max_pages = NUM_SURVEY_PAGES + self.participant._max_page_index
        else:
            max_pages = self.participant._max_page_index

        # here is the problem we need to get appname!
        r['maxpages'] = max_pages
        r['page_index'] = self._index_in_pages
        r['progress'] = f'{int(index_in_pages / max_pages * 100):d}'

        r['instructions'] = self.instructions
        exchange_rate = self.session.config.get('real_world_currency_per_point', 1)
        pay_for_correct = self.session.config.get('fee_per_correct_answer', 1)
        r['pay_for_correct_real'] = pay_for_correct * exchange_rate
        return r


class SurveyJSPage(Page):
    def post(self):
        if self.participant.is_browser_bot:
            return super().post()

        # Assuming self._form_data contains 'surveyResults'
        try:
            # Parse the JSON data from the survey
            survey_results = json.loads(self._form_data.get('surveyResults'))
            pprint(survey_results)  # For debugging purposes
            process_survey_data(self.player, survey_results)

        except json.JSONDecodeError as e:
            logger.error(f'Invalid JSON data: {e}')
        except Exception as e:
            logger.error(f'Unexpected error: {e}')

        return super().post()


def creating_session(subsession):
    subsession.training = subsession.round_number == 1
    if subsession.round_number == 1:
        condition_cycle = itertools.cycle(C.CONDITION_PATTERN)
        for participant in subsession.session.get_participants():
            condition = next(condition_cycle)
            participant.vars['condition'] = condition
            training_rounds = ['training'] * 2
            training_visibility = [True] * 2

            if condition == 'control':
                paid_blocks = ['brokerage_fee', 'brokerage_fee', 'brokerage_fee']
            else:
                paid_blocks = ['brokerage_fee', 'optional_data_fee', 'optional_data_fee']
                random.shuffle(paid_blocks)

            paid_types = []
            paid_visibility = []
            for block_type in paid_blocks:
                paid_types.extend([block_type] * 4)
                paid_visibility.extend([block_type == 'brokerage_fee'] * 4)

            participant.vars['block_order'] = paid_blocks
            participant.vars['round_types'] = training_rounds + paid_types
            participant.vars['data_visibility'] = training_visibility + paid_visibility
            participant.vars['payable_round'] = 3  # first paid round
    for p in subsession.get_players():
        participant = p.participant
        visibility = participant.vars.get('data_visibility', [False] * C.NUM_ROUNDS)
        round_types = participant.vars.get('round_types', ['training'] * C.NUM_ROUNDS)
        block_order = participant.vars.get('block_order', [])
        p.session_name = ''
        p.condition = participant.vars.get('condition', 'control')
        p.payable_round = participant.vars.get('payable_round', 3)
        p.framing = ''
        p.insiders = 0
        p.arrival_rate = 0
        p.round_type = round_types[subsession.round_number - 1] if round_types else 'training'
        p.data_available = visibility[subsession.round_number - 1] if visibility else False
        p.trade_payoff = cu(0)
        p.block_order = json.dumps(block_order) if block_order else ''


class C(BaseConstants):
    fee_per_correct_answer = Currency(1)
    NAME_IN_URL = 'main'
    PLAYERS_PER_GROUP = None
    NUM_ROUNDS = 14  # 2 training + 12 paid
    CONDITION_PATTERN = ['control', 'treatment', 'treatment', 'treatment']


class Subsession(BaseSubsession):
    training = models.BooleanField()


class Group(BaseGroup):
    pass


class Player(BasePlayer):
    session_name = models.StringField()
    condition = models.StringField()
    block_order = models.LongStringField(blank=True)
    trade_payoff = models.CurrencyField()
    stock_probability = models.IntegerField()
    confidence_rating = models.IntegerField()

    payable_round = models.IntegerField()
    data_available = models.BooleanField()
    pay_for_data = models.BooleanField()
    framing = models.StringField()
    insiders = models.FloatField()
    arrival_rate = models.FloatField()
    round_type = models.StringField()

    # WTP Certainty field
    certainty = models.IntegerField()
    # Self-assessment field
    self_assesment = models.IntegerField(
        label='On a scale from zero to ten, where zero is not at all knowledgeable about personal finance and ten is very knowledgeable about personal finance, what number would you be on the scale?',
        choices=range(11),
        widget=widgets.RadioSelect

    )

    # WTP Individual price fields
    wtp_price_10 = models.StringField()
    wtp_price_25 = models.StringField()
    wtp_price_50 = models.StringField()
    wtp_price_75 = models.StringField()
    wtp_price_100 = models.StringField()
    wtp_price_150 = models.StringField()
    wtp_price_200 = models.StringField()
    wtp_price_250 = models.StringField()
    wtp_price_300 = models.StringField()
    wtp_price_400 = models.StringField()
    wtp_price_500 = models.StringField()

    # WTP DUMP:
    wtp_prices = models.LongStringField(blank=True)

    # NASA TLX Fields
    effort = models.IntegerField()
    frustration = models.IntegerField()
    mental_demand = models.IntegerField()
    performance = models.IntegerField()
    temporal_demand = models.IntegerField()

class Event(ExtraModel):
    sender = models.Link(Player)
    timestamp = models.StringField()
    message = models.StringField()
    price = models.FloatField()
    tick_number = models.IntegerField()
    round_number = models.IntegerField()
    participant_code = models.StringField()
    order_type = models.StringField()
    order_price = models.FloatField()
    shares = models.IntegerField()
    cash = models.FloatField()


class BlockIntro(Page):
    instructions = True

    @staticmethod
    def is_displayed(player: Player):
        # New block starts at rounds 7 and 11 (after first and second paid blocks)
        return player.round_number in [7, 11]


class DataFeeDecision(Page):
    form_model = 'player'
    form_fields = ['pay_for_data']

    @staticmethod
    def is_displayed(player: Player):
        return player.round_type == 'optional_data_fee'

    @staticmethod
    def before_next_page(player: Player, timeout_happened):
        player.data_available = bool(player.pay_for_data)


class Trade(Page):
    """Placeholder trading page (intentionally empty for this version)."""

    @staticmethod
    def vars_for_template(player: Player):
        block_index = None
        block_rule = 'training'
        if player.round_number > 2:
            block_index = ((player.round_number - 3) // 4) + 1
            block_rule = player.round_type
        try:
            block_order = json.loads(player.block_order) if player.block_order else []
        except json.JSONDecodeError:
            block_order = []
        current_block_name = block_order[block_index - 1] if block_index and block_order else block_rule
        return dict(
            condition=player.condition,
            round_type=player.round_type,
            block_index=block_index,
            block_rule=current_block_name,
            data_available=player.data_available,
        )


class wtpPage2(SurveyJSPage):
    template_name = 'main/wtpPage.html'

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == C.NUM_ROUNDS

    @staticmethod
    def before_next_page(player: Player, timeout_happened):
        if player.round_number != C.NUM_ROUNDS:
            return
        payable_round = player.participant.vars.get('payable_round')
        if payable_round is not None:
            payable_player = player.in_round(payable_round)
            player.participant.vars['payoff_for_trade'] = payable_player.trade_payoff
            payable_player.payoff = payable_player.trade_payoff


class tlxPage(SurveyJSPage):

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number != 1


page_sequence = [
    BlockIntro,
    DataFeeDecision,
    Trade,
    tlxPage,
    wtpPage2,
]


def custom_export(players):
    # Define the headers for the CSV export
    yield [
        'session',
        'participant',
        'round_number',
        'tick_number',
        'timestamp',
        'message',
        'price',
        'order_type',
        'order_price',
        'shares',
        'cash',
        'sender',
    ]

    # Fetch all Event objects
    events = Event.filter()
    for event in events:
        player = event.sender
        participant = player.participant
        session = player.session

        # Yield the event data as a list
        yield [
            session.code,
            participant.code,
            event.round_number,
            event.tick_number,
            event.timestamp,
            event.message,
            event.price,
            event.order_type,  # New field
            event.order_price,  # New field
            event.shares,  # New field
            event.cash,  # New field
            player.id_in_group,  # Replace with the appropriate identifier for the player
        ]
