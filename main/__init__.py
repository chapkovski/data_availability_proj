from otree.api import *
from otree.api import Page as oTreePage
import json
from pprint import pprint
import logging
import itertools
import random
from functools import lru_cache
from pathlib import Path

import yaml

from sqlalchemy import (
    Integer,
    BigInteger,
    SmallInteger,
    String,
    Text,
    Boolean,
    Float,
    Numeric,
)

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
    3: 154,
    4: 260,
    5: 49,
    6: 58,
    7: 320,
    8: 60,
    9: 101,
    10: 334,
    11: 174,
    12: 418,
    13: 429,
    14: 190,
}


ROUND_SERIES_PATH = Path(__file__).resolve().parent.parent / "data" / "round_series.yml"


@lru_cache(maxsize=1)
def load_round_series():
    """Load round series data from YAML once per process."""
    if yaml is None:
        raise RuntimeError("PyYAML is required to load round series data.")
    if not ROUND_SERIES_PATH.exists():
        raise FileNotFoundError(f"Round series file not found at {ROUND_SERIES_PATH}")
    with ROUND_SERIES_PATH.open() as f:
        try:
            data = yaml.safe_load(f) or {}
        except Exception as e:
            raise RuntimeError(f"Failed to load round series YAML: {e}") from e
    rounds = data.get("rounds", [])
    by_round = {
        entry.get("round_number"): entry for entry in rounds if "round_number" in entry
    }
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
        logger.info(f"Processing {key}: {value}")
        try:
            # Check if the column exists in the model
            if key not in mapper.columns:
                logger.warning(f"No such field: {key}")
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
                    converted_value = value.lower() in ["true", "1", "yes"]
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
            logger.info(f"Successfully set {key} to {converted_value}")

        except ValueError as ve:
            logger.error(f'Value error for field "{key}": {value} - {ve}')
        except Exception as e:
            logger.error(f'Error setting field "{key}": {e}')


class Page(oTreePage):
    instructions = False

    def get_context_data(self, **context):
        NUM_SURVEY_PAGES = 36
        app_name = self.__module__.split(".")[0]
        page_name = self.__class__.__name__
        if page_name != "PostSurvey" and app_name == "post_exp":
            index_in_pages = self._index_in_pages + NUM_SURVEY_PAGES
        else:
            index_in_pages = self._index_in_pages
        r = super().get_context_data(**context)

        if "post_exp" in self.session.config.get("app_sequence"):
            max_pages = NUM_SURVEY_PAGES + self.participant._max_page_index
        else:
            max_pages = self.participant._max_page_index

        # here is the problem we need to get appname!
        r["maxpages"] = max_pages
        r["page_index"] = self._index_in_pages
        r["progress"] = f"{int(index_in_pages / max_pages * 100):d}"

        r["instructions"] = self.instructions
        exchange_rate = self.session.config.get("real_world_currency_per_point", 1)
        pay_for_correct = self.session.config.get("fee_per_correct_answer", 1)
        r["pay_for_correct_real"] = pay_for_correct * exchange_rate
        r["fee_amount"] = self.session.config.get("fee_amount", 4)
        r["endowment"] = self.session.config.get("endowment", 100)
        r["belief_bonus_amount"] = self.session.config.get("belief_bonus_amount", 1)
        r["forecast_bonus_amount"] = self.session.config.get("forecast_bonus_amount", 1)
        return r


class SurveyJSPage(Page):
    def post(self):
        if self.participant.is_browser_bot:
            return super().post()

        # Assuming self._form_data contains 'surveyResults'
        try:
            # Parse the JSON data from the survey
            survey_results = json.loads(self._form_data.get("surveyResults"))
            pprint(survey_results)  # For debugging purposes
            process_survey_data(self.player, survey_results)

        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON data: {e}")
        except Exception as e:
            logger.error(f"Unexpected error: {e}")

        return super().post()


def creating_session(subsession):
    # Load round series once and store in session vars for easy access
    if (
        subsession.round_number == 1
        and "round_series_by_round" not in subsession.session.vars
    ):
        subsession.session.vars["round_series_by_round"] = load_round_series()
    subsession.training = subsession.round_number == 1
    if subsession.round_number == 1:
        condition_cycle = itertools.cycle(C.CONDITION_PATTERN)
        for participant in subsession.session.get_participants():
            condition = next(condition_cycle)
            participant.vars["condition"] = condition
            participant.vars.setdefault("cumulative_bonuses", cu(0))
            training_rounds = ["training"] * 2
            training_visibility = [True] * 2

            if condition == "control":
                paid_blocks = ["brokerage_fee", "brokerage_fee", "brokerage_fee"]
            else:
                paid_blocks = [
                    "brokerage_fee",
                    "optional_data_fee",
                    "optional_data_fee",
                ]
                random.shuffle(paid_blocks)

            paid_types = []
            paid_visibility = []
            for block_type in paid_blocks:
                paid_types.extend([block_type] * 4)
                paid_visibility.extend([block_type == "brokerage_fee"] * 4)

            participant.vars["block_order"] = paid_blocks
            participant.vars["round_types"] = training_rounds + paid_types
            participant.vars["data_visibility"] = training_visibility + paid_visibility
            payable = random.choice(range(3, C.NUM_ROUNDS + 1))
            participant.vars["payable_round"] = payable
    for p in subsession.get_players():
        participant = p.participant
        visibility = participant.vars.get("data_visibility", [False] * C.NUM_ROUNDS)
        round_types = participant.vars.get("round_types", ["training"] * C.NUM_ROUNDS)
        block_order = participant.vars.get("block_order", [])
        p.session_name = ""
        p.condition = participant.vars.get("condition", "control")
        p.payable_round = participant.vars.get("payable_round", 3)
        p.round_type = (
            round_types[subsession.round_number - 1] if round_types else "training"
        )
        p.data_available = (
            visibility[subsession.round_number - 1] if visibility else False
        )
        p.investment_payoff = cu(0)
        p.cumulative_bonuses = cu(participant.vars.get("cumulative_bonuses", cu(0)))
        p.trade_payoff = cu(0)
        p.block_order = json.dumps(block_order) if block_order else ""


class C(BaseConstants):
    NAME_IN_URL = "main"
    PLAYERS_PER_GROUP = None
    NUM_ROUNDS = 14  # 2 training + 12 paid
    CONDITION_PATTERN = ["control", "treatment", "treatment", "treatment"]


class Subsession(BaseSubsession):
    training = models.BooleanField()


class Group(BaseGroup):
    pass


class Player(BasePlayer):
    session_name = models.StringField()
    condition = models.StringField()
    block_order = models.LongStringField(blank=True)
    trade_payoff = models.CurrencyField()

    payable_round = models.IntegerField()
    data_available = models.BooleanField()
    pay_for_data = models.BooleanField()
    ack_brokerage_fee = models.BooleanField(widget=widgets.CheckboxInput, label="")
    round_type = models.StringField()
    investment_amount = models.FloatField(min=0, label="Amount to invest (E$)")
    return_forecast = models.FloatField(
        min=-100, max=100, label="Forecast for next return (%)"
    )
    telemetry_payload = models.LongStringField(blank=True)
    imbalance_informative = models.BooleanField(
        label="Do you think order-flow imbalance predicts the next return?",
        widget=widgets.RadioSelectHorizontal,
    )
    # Optional placeholders for realized outcomes; can be populated by upstream process if available
    realized_return = models.FloatField(blank=True)
    imbalance_was_informative = models.BooleanField(blank=True)
    investment_payoff = models.CurrencyField(blank=True)
    cumulative_bonuses = models.CurrencyField(blank=True)
    round_payoff = models.CurrencyField(blank=True)

    # WTP Certainty field
    # Self-assessment field
    self_assesment = models.IntegerField(
        label="On a scale from zero to ten, where zero is not at all knowledgeable about personal finance and ten is very knowledgeable about personal finance, what number would you be on the scale?",
        choices=range(11),
        widget=widgets.RadioSelect,
    )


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
    form_model = "player"
    instructions = True

    @staticmethod
    def get_form_fields(player: Player):
        training_round = player.round_number <= 2
        if player.round_type == "optional_data_fee":
            return ["pay_for_data"]
        if training_round or player.round_type == "brokerage_fee":
            return ["ack_brokerage_fee"]
        return []

    @staticmethod
    def is_displayed(player: Player):
        return bool(DataFeeDecision.get_form_fields(player))

    @staticmethod
    def error_message(player: Player, values):
        training_round = player.round_number <= 2
        if (training_round or player.round_type == "brokerage_fee") and not values.get(
            "ack_brokerage_fee"
        ):
            return "Please confirm you understand the brokerage fee for this round."

    @staticmethod
    def before_next_page(player: Player, timeout_happened):
        if player.round_type == "optional_data_fee":
            player.data_available = bool(player.pay_for_data)
        else:
            player.data_available = True


def investment_amount_max(player):
    endowment = player.session.config.get("endowment", 100)
    fee_amount = player.session.config.get("fee_amount", 4)
    fee_paid = (
        player.round_number <= 2
        or player.round_type == "brokerage_fee"
        or (player.round_type == "optional_data_fee" and player.pay_for_data)
    )
    return (endowment - fee_amount) if fee_paid else endowment


class Trade(Page):
    form_model = "player"
    form_fields = ["investment_amount", "return_forecast", "imbalance_informative", "telemetry_payload"]
    instructions = True

    @staticmethod
    def get_form_fields(player: Player):
        fields = ["investment_amount", "return_forecast", "telemetry_payload"]
        # Only ask imbalance belief if data is shown (training, brokerage, or paid access)
        show_imbalance = (
            player.round_number <= 2
            or player.round_type == "brokerage_fee"
            or (player.round_type == "optional_data_fee" and player.pay_for_data)
        )
        if show_imbalance:
            fields.append("imbalance_informative")
        return fields
    @staticmethod
    def js_vars(player: Player):
        
        return dict(has_access= bool(player.data_available))
    def before_next_page(player, timeout_happened):
        # player=self.player
        print("WE ARE IN PAYOFF CALCULATION!!!!")
        print("*" * 20)
        training_round = player.round_number <= 2
        series_by_round = player.session.vars.get("round_series_by_round", {})
        round_data = (
            series_by_round.get(player.round_number, {})
            if isinstance(series_by_round, dict)
            else {}
        )

        realized_return = round_data.get("next_return")
        informative_flag = round_data.get("imbalance_informative")
        player.realized_return = realized_return
        player.imbalance_was_informative = informative_flag

        fee_amount = player.session.config.get("fee_amount", 4)
        endowment = player.session.config.get("endowment", 100)

        data_fee = (
            fee_amount
            if player.round_type == "optional_data_fee" and player.pay_for_data
            else 0
        )
        brokerage_fee = fee_amount if player.round_type == "brokerage_fee" else 0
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
        player_guess = player.field_maybe_none("imbalance_informative")
        if informative_flag is not None and player_guess is not None:
            belief_bonus = (
                player.session.config.get("belief_bonus_amount", 1)
                if (
                    bool(player_guess) == bool(informative_flag)
                    and player.data_available
                )
                else 0
            )

        forecast_bonus = 0
        player_forecast = player.field_maybe_none("return_forecast")
        if realized_return is not None and player_forecast is not None:
            if abs(player_forecast - realized_return) <= 1:
                forecast_bonus = player.session.config.get("forecast_bonus_amount", 1)

        investment_payoff = wealth - fee_total
        investment_payoff_currency = cu(investment_payoff)
        round_bonus_total = belief_bonus + forecast_bonus
        if training_round:
            investment_payoff = 0
            investment_payoff_currency = cu(0)
            round_bonus_total = 0

        player.investment_payoff = investment_payoff_currency
        player.round_payoff = cu(investment_payoff + round_bonus_total)
        player.payoff = player.round_payoff
        if player.round_number == player.payable_round:
            player.participant.vars["payoff_for_trade"] = investment_payoff_currency

        cumulative = player.participant.vars.get("cumulative_bonuses", cu(0))
        cumulative_updated = cumulative + cu(round_bonus_total)
        player.cumulative_bonuses = cumulative_updated
        player.participant.vars["cumulative_bonuses"] = cumulative_updated

    @staticmethod
    def vars_for_template(player: Player):
        has_access = bool(player.data_available)
        chart_filename = get_chart_filename(player.round_number, has_access)
        chart_path = f"paths/{chart_filename}" if chart_filename else None
        block_index = None
        block_rule = "training"
        if player.round_number > 2:
            block_index = ((player.round_number - 3) // 4) + 1
            block_rule = player.round_type
        try:
            block_order = json.loads(player.block_order) if player.block_order else []
        except json.JSONDecodeError:
            block_order = []
        current_block_name = (
            block_order[block_index - 1] if block_index and block_order else block_rule
        )
        fee_paid = (
            player.round_number <= 2
            or player.round_type == "brokerage_fee"
            or (player.round_type == "optional_data_fee" and player.pay_for_data)
        )
        fee_amount = player.session.config.get("fee_amount", 4)
        endowment = player.session.config.get("endowment", 100)
        max_invest = (endowment - fee_amount) if fee_paid else endowment
        show_imbalance_question = fee_paid or (
            player.round_type == "optional_data_fee" and player.pay_for_data
        )
        return dict(
            chart_path=chart_path,
            chart_filename=chart_filename,
            has_access=has_access,
            training_round=player.round_number <= 2,
            had_choice=player.condition == "treatment"
            and player.round_type == "optional_data_fee",
            paid_for_data=(
                player.pay_for_data
                if player.round_type == "optional_data_fee"
                else None
            ),
            condition=player.condition,
            round_type=player.round_type,
            block_index=block_index,
            block_rule=current_block_name,
            data_available=player.data_available,
            round_to_display=(
                player.round_number
                if player.round_number <= 2
                else player.round_number - 2
            ),
            max_invest=max_invest,
            fee_paid=fee_paid,
            fee_amount=fee_amount,
            endowment=endowment,
            show_imbalance_question=show_imbalance_question,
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
        fee_amount = player.session.config.get("fee_amount", 4)
        data_fee = (
            fee_amount
            if player.round_type == "optional_data_fee" and player.pay_for_data
            else 0
        )
        brokerage_fee = (
            fee_amount
            if (training_round or player.round_type == "brokerage_fee")
            else 0
        )
        fee_total = data_fee + brokerage_fee

        realized_return = player.field_maybe_none("realized_return")
        return_forecast = player.field_maybe_none("return_forecast")
        imbalance_was_informative = player.field_maybe_none("imbalance_was_informative")
        imbalance_informative = player.field_maybe_none("imbalance_informative")
        investment_amount = player.field_maybe_none("investment_amount")
        round_payoff = player.field_maybe_none("round_payoff")
        investment_payoff = player.field_maybe_none("investment_payoff")

        forecast_within_band = (
            abs(return_forecast - realized_return) <= 1
            if (realized_return is not None and return_forecast is not None)
            else None
        )
        imbalance_label = "Yes" if imbalance_was_informative else "No"
        forecast_label = "Yes" if forecast_within_band else "No"
        belief_bonus_display = (
            player.session.config.get("belief_bonus_amount", 1)
            if (
                imbalance_was_informative is not None
                and imbalance_informative is not None
                and bool(imbalance_informative) == bool(imbalance_was_informative)
                and has_access
            )
            else 0
        )
        forecast_bonus_display = (
            player.session.config.get("forecast_bonus_amount", 1)
            if forecast_within_band
            else 0
        )
        round_to_display = (
            player.round_number if training_round else player.round_number - 2
        )
        cumulative_bonuses = player.field_maybe_none("cumulative_bonuses") or cu(0)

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
            imbalance_label=imbalance_label,
            forecast_label=forecast_label,
            belief_bonus_display=belief_bonus_display,
            forecast_bonus_display=forecast_bonus_display,
            round_to_display=round_to_display,
            endowment=player.session.config.get("endowment", 100),
            round_type=player.round_type,
            cumulative_bonuses=cumulative_bonuses,
            investment_payoff=investment_payoff,
        )


class wtpPage2(SurveyJSPage):
    template_name = "main/wtpPage.html"


page_sequence = [
    BlockIntro,
    DataFeeDecision,
    Trade,
    RoundFeedback,
]
