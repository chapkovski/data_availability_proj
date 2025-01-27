from otree.api import *
from otree.api import Page as oTreePage
import pandas as pd
import itertools
import json
from pprint import pprint
import csv
from user_agents import parse
from starlette.responses import RedirectResponse

country_file_path = './data/countries.csv'
country_df = pd.read_csv(country_file_path)

# Assuming the column containing country names is named "Country"
# Replace "Country" with the actual column name if it's different


import logging
from sqlalchemy import Integer, BigInteger, SmallInteger, String, Text, Boolean, Float, Numeric

from sqlalchemy.inspection import inspect

import random

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

doc = """
Zoican, Khapko, Chapkovski: data availability and insider information experiment
"""


def process_data(player, data):
    logger.info(f"Got data: {data}")
    # if it contains utcTime, and message keys then process it
    if 'utcTime' in data and 'message' in data:
        # Parse and map the data to create an Event instance
        event = Event.create(
            sender=player,
            timestamp=data.get('utcTime'),  # Map 'utcTime' to 'timestamp'
            message=data.get('message', ''),  # Default to empty string if 'message' is missing
            price=data.get('price'),  # Use the value from data if it exists, otherwise default to 0.0
            tick_number=data.get('tick_number'),  # Use the value from data if it exists, otherwise default to 0
            round_number=player.round_number,
            participant_code=player.participant.code,  # Assuming the player model has a related participant with a code
            order_type=data.get('order_type'),  # Default to empty string if not provided
            order_price=data.get('order_price'),  # Default to 0.0 if not provided
            shares=data.get('shares'),  # Default to 0 if not provided
            cash=data.get('cash'),
        )

        logger.info(f"Event created: {event}")
        if 'totalWealth' in data:
            player.trade_payoff = data['totalWealth']
        if data.get('message') == 'quiz_response':
            player.stock_probability = data.get('stockProbability')
            player.confidence_rating = data.get('confidenceRating')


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
        if page_name != 'PostSurvey' and app_name == 'post':
            index_in_pages = self._index_in_pages + NUM_SURVEY_PAGES
        else:
            index_in_pages = self._index_in_pages
        r = super().get_context_data(**context)

        if 'post' in self.session.config.get('app_sequence'):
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


# Read the CSV file into a DataFrame
df = pd.read_csv('data/between.csv')
print(df)
# Endless loop to iterate over the rows
session_iterator = itertools.cycle(df.iterrows())


# Read CSV file into a pandas DataFrame
def csv_to_js_vars(file_path, round_value=None):
    """
    Reads a CSV file, optionally filters by a specific round value,
    and returns an array of dictionaries.

    Args:
        file_path (str): Path to the CSV file.
        round_value (int or str, optional): Round number to filter rows.

    Returns:
        list: Array of dictionaries filtered by the specified round.
    """
    # Read the CSV file and drop the first column
    df = pd.read_csv(file_path)
    df = df.drop(df.columns[0], axis=1)

    # Filter by round if round_value is provided
    if round_value is not None:
        df = df[df['round'] == round_value]

    # Convert DataFrame to an array of dictionaries
    array_of_dicts = df.to_dict(orient='records')
    return array_of_dicts  # Return JSON-compatible list of dicts


# Example usage
file_path_price = "./data/price_withtrain.csv"  # Path to price CSV
file_path_orders = "./data/orders_withtrain_S1.csv"  # Path to orders CSV


def creating_session(subsession):
    subsession.training = subsession.round_number == 1

    if subsession.round_number == 1:
        participant_iterator = iter(subsession.session.get_participants())  # Create an iterator for participants

        while True:
            try:
                # Get the first participant
                p1 = next(participant_iterator)

                # Try to get the second participant, if available
                try:
                    p2 = next(participant_iterator)
                except StopIteration:
                    p2 = None  # No second participant available

                # Get the next session data
                _, session_data = next(session_iterator)

                # Assign values to the first participant
                p1.vars['session_name'] = session_data['session_name']
                p1.vars['framing'] = session_data['framing']
                p1.vars['insiders'] = C.INSIDER_VALUES[session_data['insiders']]
                p1.vars['arrival_rate'] = C.ARRIVAL_RATE_VALUES[session_data['arrival_rate']]
                p1.vars['payable_round'] = random.choice([2, 3])
                if p1.id_in_session % 2 == 0:
                    p1.vars['data_available'] = [True, True, False]
                else:
                    p1.vars['data_available'] = [True, False, True]
                # Assign the same values to the second participant, if available
                if p2:
                    p2.vars['session_name'] = session_data['session_name']
                    p2.vars['payable_round'] = random.choice([2, 3])
                    p2.vars['framing'] = session_data['framing']
                    p2.vars['insiders'] = C.INSIDER_VALUES[session_data['insiders']]
                    p2.vars['arrival_rate'] = C.ARRIVAL_RATE_VALUES[session_data['arrival_rate']]
                    if p2.id_in_session % 2 == 0:
                        p2.vars['data_available'] = [True, True, False]
                    else:
                        p2.vars['data_available'] = [True, False, True]
            except StopIteration:
                # Stop when there are no more participants to process
                break

    for p in subsession.get_players():
        p.session_name = p.participant.vars['session_name']
        p.payable_round = p.participant.vars['payable_round']
        p.framing = p.participant.vars['framing']
        p.insiders = p.participant.vars['insiders']
        p.arrival_rate = p.participant.vars['arrival_rate']
        p.data_available = p.participant.vars['data_available'][subsession.round_number - 1]


class C(BaseConstants):
    fee_per_correct_answer = Currency(1)
    COUNTRIES = country_df['Country'].tolist()
    NAME_IN_URL = 'main'
    PLAYERS_PER_GROUP = None
    NUM_ROUNDS = 3
    # Corresponding numeric values
    INSIDER_VALUES = {
        "High": 0.7,
        "Low": 0.3
    }

    ARRIVAL_RATE_VALUES = {
        "High": 1.00,
        "Low": 0.5
    }


class Subsession(BaseSubsession):
    training = models.BooleanField()


class Group(BaseGroup):
    pass


class Player(BasePlayer):

    @property
    def file_path_orders(self):
        if self.session_name == '5':
            file_path_orders = "./data/orders_withtrain_S2.csv"
        else:
            file_path_orders = f"./data/orders_withtrain_S{self.session_name}.csv"
        return file_path_orders

    session_name = models.StringField()
    trade_payoff = models.CurrencyField()
    stock_probability = models.IntegerField()
    confidence_rating = models.IntegerField()

    def set_payoff(self):
        payable_round = self.payable_round
        p = self.in_round(payable_round)
        self.participant.vars['payoff_for_trade'] = p.trade_payoff
        self.payoff = self.payoff_for_quiz + p.trade_payoff

    #   global params
    payable_round = models.IntegerField()
    consent = models.BooleanField()
    data_available = models.BooleanField()
    framing = models.StringField()
    insiders = models.FloatField()
    arrival_rate = models.FloatField()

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

    # Literacy Quiz Fields
    savings_interest = models.StringField()
    inflation_effect = models.StringField()
    bond_risk = models.StringField()
    mortgage_comparison = models.StringField()
    asset_fluctuations = models.StringField()
    investment_risk = models.StringField()
    long_term_returns = models.StringField()
    stock_mutual_fund_loss = models.StringField()
    mutual_fund_definition = models.StringField()
    mutual_fund_statements = models.StringField()
    bond_investment = models.StringField()
    credit_card_payment = models.StringField()
    num_quiz_questions = models.IntegerField()
    num_correct_answers = models.IntegerField()
    payoff_for_quiz = models.CurrencyField()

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
    # comprehsion quiz fields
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
            ('c', "Any negative balance is subtracted from your end-of-round portfolio value."),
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

    #     demographic fields
    gender = models.StringField()
    age = models.IntegerField()

    nationality = models.StringField()
    education = models.StringField()
    study_major = models.StringField()
    course_financial = models.BooleanField(label='Did you take any course focused on financial markets')
    experiment_before = models.BooleanField(label='Have you been taken part in an experiment before?')
    trading_experience = models.BooleanField(label='Do you have any trading experience?')
    online_trading_experience = models.BooleanField(label='Do you use mobile trading apps?')
    trading_frequency = models.StringField(
        label='How often do you trade online?')
    portfolio_frequency = models.StringField(
        label='How often do you check the value of your portfolio?')
    asset_class = models.StringField(
        label='Which asset class do you trade the most?')
    use_leverage = models.StringField(
        label='Do you use leverage (e.g., trading on margin)?')

    # Feedback questions
    purpose = models.LongStringField(label='What do you think is the purpose of this study?', default='')
    difficulty = models.LongStringField(label='Did you encounter any difficulty throughout the experiment?', default='')
    open_comment = models.LongStringField(
        label='We value your feedback on the usability of this platform. Please share any technical issues, glitches, bugs, or suggestions for improvement to help us enhance your experience.')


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


# PAGES
class Consent(Page):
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
                print(f"{f'user_agent_{k}'} not found in player model")
        return super().get(*args, **kwargs)

    form_model = 'player'
    form_fields = ['consent']

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == 1


class Instructions(Page):

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == 1


class comprehensionQuestions(Page):
    instructions = True

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == 1

class PlatformDescription(Page):
    instructions = True
    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == 1

class selfAssessment(Page):
    form_model = 'player'
    form_fields = ['self_assesment']

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == 1


class Trade(Page):
    live_method = 'process_data'

    @staticmethod
    def is_displayed(player: Player):
        return True  # player.round_number != 1

    @staticmethod
    def js_vars(player: Player):
        price_data = csv_to_js_vars(file_path_price, player.round_number - 1)
        order_data = csv_to_js_vars(player.file_path_orders, player.round_number - 1)

        tick_frequency = player.session.config['tick_frequency']
        num_of_ticks_in_day = len(price_data)
        day_duration = tick_frequency * num_of_ticks_in_day
        dayRemainingTime = day_duration * 1000
        market_signal_strength = 'High' if player.data_available else 'Low'
        if player.framing == 'Premium':
            no_data_message = player.session.config['premium_message']
        else:
            no_data_message = player.session.config['neutral_message']
        return dict(
            framing=player.framing,
            insiders=player.insiders,
            arrival_rate=player.arrival_rate,
            data_available=player.data_available,
            tick_frequency=tick_frequency,
            num_of_ticks_in_day=num_of_ticks_in_day,
            day_duration=day_duration,
            dayRemainingTime=dayRemainingTime,
            roundNumber=player.round_number,
            training=player.subsession.training,
            priceData=price_data,
            orderData=order_data,
            midday_quiz_tick=player.session.config['midday_quiz_tick'],
            no_data_message=no_data_message,
            market_signal_strength=market_signal_strength
        )


class wtpPage1(SurveyJSPage):
    template_name = 'main/wtpPage.html'

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == 1


class wtpPage2(SurveyJSPage):
    template_name = 'main/wtpPage.html'

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == 3


class tlxPage(SurveyJSPage):

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number != 1


class literacyQuiz(SurveyJSPage):
    # form_model = 'player'
    # form_fields = ['literacy']

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == C.NUM_ROUNDS

    @staticmethod
    def before_next_page(player, timeout_happened):
        # Path to the CSV file
        csv_path = './data/fin_quiz_answers.csv'

        # Read correct answers from the CSV file
        correct_answers = {}
        df = pd.read_csv(csv_path)

        # Count the number of rows
        player.num_quiz_questions = len(df)

        # Create a dictionary for correct answers
        correct_answers = dict(zip(df['variable_name'], df['correct_answer']))

        # Initialize the count for correct answers
        num_correct_answers = 0

        # Check each quiz question for correctness
        for question, correct_answer in correct_answers.items():
            # Get the player's answer using getattr
            try:
                player_answer = getattr(player, question, None)
            except TypeError:
                player_answer = None
            if player_answer == correct_answer:
                num_correct_answers += 1

        # Store the number of correct answers in the player model
        player.num_correct_answers = num_correct_answers

        # Calculate the payoff based on a predefined fee per correct answer
        fee_per_correct = player.session.config.get('fee_per_correct_answer', 1)
        player.payoff_for_quiz = num_correct_answers * fee_per_correct
        player.set_payoff()


class Demographics(SurveyJSPage):
    @staticmethod
    def js_vars(player: Player):
        return dict(
            countries=C.COUNTRIES
        )

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == C.NUM_ROUNDS


class Payoff(Page):
    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == C.NUM_ROUNDS


class FinalForProlific(Page):
    @staticmethod
    def is_displayed(player: Player):
        prol = player.session.config.get('for_prolific', False)
        return player.round_number == C.NUM_ROUNDS and prol

    def get(self):
        prol = self.player.session.config.get('for_prolific', False)
        if not prol:
            return super().get()
        base_return_url = self.session.config.get("prolific_base_return_url", "https://cnn.com")

        if not self.participant.label:
            ending = self.session.config.get("prolific_no_id_code", 'NO_ID')
        else:
            ending = self.session.config.get("prolific_return_code", 'CW6532UV')
        full_return_url = f"{base_return_url}{ending}"
        return RedirectResponse(full_return_url)
class CommentPage(Page):
    form_model = 'player'
    form_fields = ['open_comment']

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == C.NUM_ROUNDS

page_sequence = [
    Consent,
    Instructions,
    comprehensionQuestions,
    selfAssessment,
    PlatformDescription,
    Trade,
    wtpPage1,
    tlxPage,
    wtpPage2,
    literacyQuiz,
    Demographics,
    Payoff,
    CommentPage,
    FinalForProlific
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
