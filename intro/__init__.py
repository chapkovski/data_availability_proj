from otree.api import *
from otree.api import Page as oTreePage
import json
from pprint import pprint
import logging
from pathlib import Path
from functools import lru_cache
from sqlalchemy import Integer, BigInteger, SmallInteger, String, Text, Boolean, Float, Numeric
from sqlalchemy.inspection import inspect
import itertools
from user_agents import parse
import yaml

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

doc = """
Introductory, consent, and round-1-only pages.
"""

SURVEY_PATH = Path(__file__).resolve().parent.parent / "data" / "comprehension_questions.yml"


def _format_placeholders(obj, context):
    if isinstance(obj, dict):
        return {k: _format_placeholders(v, context) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_format_placeholders(v, context) for v in obj]
    if isinstance(obj, str):
        try:
            return obj.format_map(context)
        except Exception:
            return obj
    return obj


@lru_cache(maxsize=None)
def load_comprehension_survey(fee_amount, condition):
    if yaml is None:
        raise RuntimeError("PyYAML is required to load comprehension survey.")
    if not SURVEY_PATH.exists():
        raise FileNotFoundError(f"Comprehension survey file not found at {SURVEY_PATH}")
    with SURVEY_PATH.open() as f:
        data = yaml.safe_load(f) or {}
    context = {"fee": fee_amount}
    formatted = _format_placeholders(data, context)
    if condition != "treatment":
        pages = formatted.get("pages", [])
        if pages:
            elements = pages[0].get("elements", [])
            pages[0]["elements"] = [
                el
                for el in elements
                if el.get("name") not in {"data_fee_block", "brokerage_fee_block"}
            ]
    return formatted


def process_survey_data(player, survey_results):
    mapper = inspect(player.__class__)

    for key, value in survey_results.items():
        logger.info(f'Processing {key}: {value}')
        try:
            if key not in mapper.columns:
                logger.warning(f'No such field: {key}')
                continue

            column = mapper.columns[key]
            column_type = column.type

            if isinstance(column_type, (Integer, BigInteger, SmallInteger)):
                if isinstance(value, int):
                    converted_value = value
                elif isinstance(value, str) and value.isdigit():
                    converted_value = int(value)
                else:
                    converted_value = int(value)
            elif isinstance(column_type, (String, Text)):
                converted_value = str(value)
            elif isinstance(column_type, Boolean):
                if isinstance(value, bool):
                    converted_value = value
                elif isinstance(value, str):
                    converted_value = value.lower() in ['true', '1', 'yes']
                else:
                    converted_value = bool(value)
            elif isinstance(column_type, (Float, Numeric)):
                converted_value = float(value)
            else:
                converted_value = value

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

        r['maxpages'] = max_pages
        r['page_index'] = self._index_in_pages
        r['progress'] = f'{int(index_in_pages / max_pages * 100):d}'
        r['instructions'] = self.instructions
        exchange_rate = self.session.config.get('real_world_currency_per_point', 1)
        pay_for_correct = self.session.config.get('fee_per_correct_answer', 1)
        r['pay_for_correct_real'] = pay_for_correct * exchange_rate
        r['fee_amount'] = self.session.config.get('fee_amount', 4)
        r['endowment'] = self.session.config.get('endowment', 100)
        r['forecast_bonus_amount'] = self.session.config.get('forecast_bonus_amount', 1)
        r['belief_bonus_amount'] = self.session.config.get('belief_bonus_amount', 1)
        r['condition'] = self.participant.vars.get('condition', 'treatment')
        return r


class SurveyJSPage(Page):
    def post(self):
        if self.participant.is_browser_bot:
            return super().post()

        try:
            survey_results = json.loads(self._form_data.get('surveyResults'))
            pprint(survey_results)
            process_survey_data(self.player, survey_results)
            self.player.attention_check_passed = self.player.attention_check == "third_option"

            
        except json.JSONDecodeError as e:
            logger.error(f'Invalid JSON data: {e}')
        except Exception as e:
            logger.error(f'Unexpected error: {e}')

        return super().post()


class C(BaseConstants):
    NAME_IN_URL = 'intro'
    PLAYERS_PER_GROUP = None
    NUM_ROUNDS = 1
    # To reintroduce control participants, add "control" entries to this list
    # (e.g. ["control", "treatment", "treatment", "treatment"]). Currently
    # every participant is assigned to treatment (zero control participants).
    CONDITION_PATTERN = ["treatment"]


class Subsession(BaseSubsession):
    pass


class Group(BaseGroup):
    pass


def creating_session(subsession):
    if subsession.round_number != 1:
        return
    condition_cycle = itertools.cycle(C.CONDITION_PATTERN)
    for participant in subsession.session.get_participants():
        if "condition" in participant.vars:
            continue
        participant.vars["condition"] = next(condition_cycle)
    for player in subsession.get_players():
        player.condition = player.participant.vars.get("condition", "treatment")


class Player(BasePlayer):
    consent = models.BooleanField()
    condition = models.StringField()

    # BLOCK OF USER AGENT INFO
    user_agent_browser = models.StringField()
    user_agent_browser_version = models.StringField()
    user_agent_os = models.StringField()
    user_agent_os_version = models.StringField()
    user_agent_device = models.StringField()
    user_agent_is_bot = models.BooleanField()
    user_agent_is_mobile = models.BooleanField()
    user_agent_is_tablet = models.BooleanField()
    user_agent_is_pc = models.BooleanField()

    # comprehension quiz fields
    attention_check = models.StringField(blank=True)
    attention_check_passed = models.BooleanField(blank=True)
    q1 = models.StringField(
        label="When you receive market data about other traders, which of the following is true?",
        widget=widgets.RadioSelect,
        choices=[
            ('a', "You can always tell which trades come from informed traders."),
            ('b', "You know the percentage of informed traders but not which trades are theirs."),
            ('c', "All traders in the market are informed traders."),
            ('d', "You can see future price movements from the trading data."),
        ],
    )
    q2 = models.StringField(
        label="In the good state, what happens to stock prices?", widget=widgets.RadioSelect,
        choices=[
            ('a', "Prices always go up."),
            ('b', "Prices have a 50% chance of going up or down."),
            ('c', "Prices have an 80% chance of going up and 20% chance of going down."),
            ('d', "Prices have a 15% chance of going up."),
        ],
    )
    q3 = models.StringField(
        label="Which of these actions is NOT allowed in the trading game?", widget=widgets.RadioSelect,
        choices=[
            ('a', "Buying when you don't own any stock."),
            ('b', "Selling when you own one unit of stock."),
            ('c', "Owning two units of stock at once."),
            ('d', "Having a negative cash balance."),
        ],
    )
    q4 = models.StringField(
        label="How do informed traders behave in the market?", widget=widgets.RadioSelect,
        choices=[
            ('a', "They buy in good states and sell in bad states."),
            ('b', "They buy in bad states and sell in good states."),
            ('c', "They trade randomly like noise traders."),
            ('d', "They never trade at all."),
        ],
    )
    q5 = models.StringField(
        label="How does borrowing money affect your final payoff?", widget=widgets.RadioSelect,
        choices=[
            ('a', "It has no effect."),
            ('b', "You pay interest on borrowed amounts."),
            ('c', "Any negative balance is subtracted from your end-of-day portfolio value."),
            ('d', "Borrowing is not allowed."),
        ],
    )
    q6 = models.StringField(
        label="What happens when noise traders place orders?",
        widget=widgets.RadioSelect,
        choices=[
            ('a', "They always buy."),
            ('b', "They always sell."),
            ('c', "They buy or sell randomly with equal probability."),
            ('d', "They follow informed traders' actions."),
        ],
    )

    # Self-assessment field
    self_assesment = models.IntegerField(
        label='On a scale from zero to ten, where zero is not at all knowledgeable about personal finance and ten is very knowledgeable about personal finance, what number would you be on the scale?',
        choices=range(11),
        widget=widgets.RadioSelect
    )

    # WTP Certainty field
class Consent(Page):
    form_model = 'player'
    form_fields = ['consent']

    def get(self, *args, **kwargs):
        user_agent_string = self.request.headers.get('User-Agent')
        user_agent = parse(user_agent_string)

        res = {
            'browser': user_agent.browser.family,
            'browser_version': user_agent.browser.version_string,
            'os': user_agent.os.family,
            'os_version': user_agent.os.version_string,
            'device': user_agent.device.family,
            'is_mobile': user_agent.is_mobile,
            'is_tablet': user_agent.is_tablet,
            'is_pc': user_agent.is_pc,
            'is_bot': user_agent.is_bot
        }
        for k, v in res.items():
            try:
                self.player.__setattr__(f'user_agent_{k}', v)
            except AttributeError:
                logger.warning(f"{f'user_agent_{k}'} not found in player model")
        return super().get(*args, **kwargs)


class Instructions(Page):
    pass


class comprehensionQuestions(SurveyJSPage):
    instructions = True
    @staticmethod
    def js_vars(player: Player):
        fee_amount = player.session.config.get('fee_amount', 4)
        condition = player.participant.vars.get('condition', 'treatment')
        survey = load_comprehension_survey(fee_amount, condition)
        return dict(
            survey_json=survey
        )


class selfAssessment(Page):
    form_model = 'player'
    form_fields = ['self_assesment']


page_sequence = [
    Consent,
    Instructions,
    comprehensionQuestions,
    selfAssessment,
]
