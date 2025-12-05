from otree.api import *
from otree.api import Page as oTreePage
import json
from pprint import pprint
import logging
import itertools
import random
from functools import lru_cache
from pathlib import Path
try:
    import yaml
except ImportError:
    yaml = None
from sqlalchemy import Integer, BigInteger, SmallInteger, String, Text, Boolean, Float, Numeric

from sqlalchemy.inspection import inspect

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

doc = """
Zoican, Khapko, Chapkovski: data availability and insider information experiment
"""


ROUND_SEEDS = {
    1: 22,
    2: 33,
    3: 49,
    4: 58,
    5: 60,
    6: 101,
    7: 154,
    8: 174,
    9: 190,
    10: 260,
    11: 320,
    12: 334,
    13: 418,
    14: 429,
}


ROUND_SERIES_PATH = Path(__file__).resolve().parent.parent / "data" / "round_series.yml"


@lru_cache(maxsize=1)
def load_round_series():
    """Load round series data from YAML once per process."""
    if yaml is None:
        logger.warning("PyYAML not installed; round series data unavailable.")
        return {}
    if not ROUND_SERIES_PATH.exists():
        logger.warning(f"Round series file not found at {ROUND_SERIES_PATH}")
        return {}
    with ROUND_SERIES_PATH.open() as f:
        try:
            data = yaml.safe_load(f) or {}
        except Exception as e:
            logger.error(f"Failed to load round series YAML: {e}")
            return {}
    rounds = data.get("rounds", [])
    by_round = {entry.get("round_number"): entry for entry in rounds if "round_number" in entry}
    return by_round


def get_chart_filename(round_number: int, has_access: bool) -> str | None:
    """Return the chart filename for the given round and access status."""
    seed = ROUND_SEEDS.get(round_number)
    if seed is None:
        return None
    access_flag = "access" if has_access else "noaccess"
    return f"round_{round_number:02d}_{access_flag}_seed_{seed}.png"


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
        r['fee_amount'] = self.session.config.get('fee_amount', 4)
        r['endowment'] = self.session.config.get('endowment', 100)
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
    # Load round series once and store in session vars for easy access
    if subsession.round_number == 1 and 'round_series_by_round' not in subsession.session.vars:
        subsession.session.vars['round_series_by_round'] = load_round_series()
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
    investment_amount = models.FloatField(min=0, max=100, label="Amount to invest (E$)")
    return_forecast = models.FloatField(min=-100, max=100, label="Forecast for next return (%)")
    imbalance_informative = models.BooleanField(label="Do you think order-flow imbalance predicts the next return?")
    # Optional placeholders for realized outcomes; can be populated by upstream process if available
    realized_return = models.FloatField(blank=True)
    imbalance_was_informative = models.BooleanField(blank=True)
    round_payoff = models.CurrencyField(blank=True)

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
        # Show at the start of each paid block
        return player.round_number in [3, 7, 11]

    @staticmethod
    def vars_for_template(player: Player):
        if player.round_number < 3:
            return {}
        block_index = ((player.round_number - 3) // 4) + 1
        try:
            block_order = json.loads(player.block_order) if player.block_order else []
        except json.JSONDecodeError:
            block_order = []
        block_rule = block_order[block_index - 1] if block_order else player.round_type
        return dict(
            block_index=block_index,
            block_rule=block_rule,
        )


class DataFeeDecision(Page):
    form_model = 'player'
    form_fields = ['pay_for_data']
    instructions = True

    @staticmethod
    def is_displayed(player: Player):
        return player.condition == 'treatment' and player.round_type == 'optional_data_fee'

    @staticmethod
    def before_next_page(player: Player, timeout_happened):
        player.data_available = bool(player.pay_for_data)


class Trade(Page):
    form_model = 'player'
    form_fields = ['investment_amount', 'return_forecast', 'imbalance_informative']
    instructions = True

    @staticmethod
    def error_message(player: Player, values):
        # Enforce that investment is within endowment (E$100)
        invest = values.get('investment_amount')
        if invest is None:
            return

        endowment = player.session.config.get('endowment', 100)
        fee_amount = player.session.config.get('fee_amount', 4)
        fee_paid = (
            player.round_number <= 2
            or player.round_type == 'brokerage_fee'
            or (player.round_type == 'optional_data_fee' and player.pay_for_data)
        )
        max_invest = (endowment - fee_amount) if fee_paid else endowment

        if invest < 0 or invest > max_invest:
            return f"Investment must be between 0 and {max_invest} E$ in this round."

    @staticmethod
    def before_next_page(player: Player, timeout_happened):
        training_round = player.round_number <= 2
        series_by_round = player.session.vars.get('round_series_by_round', {})
        round_data = series_by_round.get(player.round_number, {}) if isinstance(series_by_round, dict) else {}

        realized_return = round_data.get('next_return')
        informative_flag = round_data.get('imbalance_informative')
        player.realized_return = realized_return
        player.imbalance_was_informative = informative_flag

        fee_amount = player.session.config.get('fee_amount', 4)
        endowment = player.session.config.get('endowment', 100)

        data_fee = fee_amount if player.round_type == 'optional_data_fee' and player.pay_for_data else 0
        brokerage_fee = fee_amount if player.round_type == 'brokerage_fee' else 0
        training_fee = fee_amount if training_round else 0
        fee_total = data_fee + brokerage_fee + training_fee

        fee_paid = fee_total > 0
        max_invest = (endowment - fee_amount) if fee_paid else endowment
        invest = player.investment_amount or 0
        invest = max(0, min(invest, max_invest))
        cash = endowment - invest

        if realized_return is None:
            wealth = endowment  # fallback if no data
        else:
            wealth = cash + invest * (1 + realized_return / 100)

        belief_bonus = 0
        if informative_flag is not None and player.imbalance_informative is not None:
            belief_bonus = 1 if bool(player.imbalance_informative) == bool(informative_flag) else 0

        forecast_bonus = 0
        if realized_return is not None and player.return_forecast is not None:
            if abs(player.return_forecast - realized_return) <= 1:
                forecast_bonus = 1

        payoff_val = wealth - fee_total + belief_bonus + forecast_bonus
        if training_round:
            payoff_val = 0

        player.round_payoff = cu(payoff_val)
        player.payoff = player.round_payoff

    @staticmethod
    def vars_for_template(player: Player):
        has_access = bool(player.data_available)
        chart_filename = get_chart_filename(player.round_number, has_access)
        chart_path = f'paths/{chart_filename}' if chart_filename else None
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
        fee_paid = (
            player.round_number <= 2
            or player.round_type == 'brokerage_fee'
            or (player.round_type == 'optional_data_fee' and player.pay_for_data)
        )
        fee_amount = player.session.config.get('fee_amount', 4)
        endowment = player.session.config.get('endowment', 100)
        max_invest = (endowment - fee_amount) if fee_paid else endowment
        return dict(
            chart_path=chart_path,
            chart_filename=chart_filename,
            has_access=has_access,
            training_round=player.round_number <= 2,
            had_choice=player.condition == 'treatment' and player.round_type == 'optional_data_fee',
            paid_for_data=player.pay_for_data if player.round_type == 'optional_data_fee' else None,
            condition=player.condition,
            round_type=player.round_type,
            block_index=block_index,
            block_rule=current_block_name,
            data_available=player.data_available,
            round_to_display=player.round_number if player.round_number <= 2 else player.round_number - 2,
            max_invest=max_invest,
            fee_paid=fee_paid,
            fee_amount=fee_amount,
            endowment=endowment,
        )


class RoundFeedback(Page):
    instructions = True
    @staticmethod
    def is_displayed(player: Player):
        # Show after every trading decision
        return True

    @staticmethod
    def vars_for_template(player: Player):
        has_access = bool(player.data_available)
        training_round = player.round_number <= 2
        fee_amount = player.session.config.get('fee_amount', 4)
        data_fee = fee_amount if player.round_type == 'optional_data_fee' and player.pay_for_data else 0
        brokerage_fee = fee_amount if player.round_type == 'brokerage_fee' else 0
        training_fee = fee_amount if training_round else 0
        fee_total = data_fee + brokerage_fee + training_fee

        realized_return = player.field_maybe_none('realized_return')
        return_forecast = player.field_maybe_none('return_forecast')
        imbalance_was_informative = player.field_maybe_none('imbalance_was_informative')
        imbalance_informative = player.field_maybe_none('imbalance_informative')
        investment_amount = player.field_maybe_none('investment_amount')
        round_payoff = player.field_maybe_none('round_payoff')

        forecast_within_band = None
        if realized_return is not None and return_forecast is not None:
            forecast_within_band = abs(return_forecast - realized_return) <= 1
        realized_return_present = realized_return is not None
        imbalance_present = imbalance_was_informative is not None
        forecast_checked = forecast_within_band is not None
        imbalance_label = None
        forecast_label = None
        if imbalance_present:
            imbalance_label = "Yes" if imbalance_was_informative else "No"
        if forecast_checked:
            forecast_label = "Yes" if forecast_within_band else "No"
        belief_bonus_display = None
        if imbalance_present and imbalance_informative is not None:
            belief_bonus_display = 1 if bool(imbalance_informative) == bool(imbalance_was_informative) else 0
        forecast_bonus_display = None
        if forecast_checked:
            forecast_bonus_display = 1 if forecast_within_band else 0
        belief_bonus_present = belief_bonus_display is not None
        forecast_bonus_present = forecast_bonus_display is not None
        round_to_display = player.round_number if training_round else player.round_number - 2

        return dict(
            training_round=training_round,
            investment_amount=investment_amount,
            imbalance_informative=imbalance_informative,
            return_forecast=return_forecast,
            realized_return=realized_return,
            imbalance_was_informative=imbalance_was_informative,
            round_payoff=round_payoff,
            data_fee=data_fee,
            brokerage_fee=brokerage_fee,
            fee_total=fee_total,
            has_access=has_access,
            forecast_within_band=forecast_within_band,
            realized_return_present=realized_return_present,
            imbalance_present=imbalance_present,
            forecast_checked=forecast_checked,
            imbalance_label=imbalance_label,
            forecast_label=forecast_label,
            belief_bonus_display=belief_bonus_display,
            forecast_bonus_display=forecast_bonus_display,
            belief_bonus_present=belief_bonus_present,
            forecast_bonus_present=forecast_bonus_present,
            round_to_display=round_to_display,
            endowment=player.session.config.get('endowment', 100),
        )


class wtpPage2(SurveyJSPage):
    template_name = 'main/wtpPage.html'


page_sequence = [
    BlockIntro,
    DataFeeDecision,
    Trade,
    RoundFeedback,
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
