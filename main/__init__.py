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


def get_round_seed(player) -> int | None:
    """Return the simulation seed for the player's round, read from round_series.yml."""
    series_by_round = player.session.vars.get("round_series_by_round", {})
    if not isinstance(series_by_round, dict):
        return None
    round_data = series_by_round.get(player.round_number, {})
    return round_data.get("seed")


def get_chart_filename(round_number: int, has_access: bool, seed) -> str | None:
    """Return the chart filename for the given round and access status."""
    if seed is None:
        return None
    access_flag = "access" if has_access else "noaccess"
    return f"round_{round_number:02d}_{access_flag}_seed_{seed}.png"


def build_round_schedule(condition: str) -> list[str]:
    """Build the per-participant sequence of round types.

    Each treatment participant faces exactly ``C.NUM_PAID_DATA_ROUNDS`` paid-data
    days and the remaining paid rounds as free-data days (6 and 6 of the 12),
    in a randomly shuffled order. The shuffle is independent across participants,
    so the order differs by participant but the 6/6 split is guaranteed for
    everyone (rather than only holding in expectation).
    """
    training_rounds = [C.ROUND_TYPE_TRAINING] * C.NUM_TRAINING_ROUNDS
    if condition == "control":
        paid_rounds = [C.ROUND_TYPE_FREE] * C.NUM_PAID_ROUNDS
    else:
        n_paid = C.NUM_PAID_DATA_ROUNDS
        paid_rounds = (
            [C.ROUND_TYPE_PAID] * n_paid
            + [C.ROUND_TYPE_FREE] * (C.NUM_PAID_ROUNDS - n_paid)
        )
        random.shuffle(paid_rounds)
    return training_rounds + paid_rounds


def compute_data_available(player) -> bool:
    if player.round_number <= C.NUM_TRAINING_ROUNDS:
        return True
    if player.condition == "control":
        return True
    if player.round_type == C.ROUND_TYPE_FREE:
        return True
    return bool(player.field_maybe_none('pay_for_data'))


def data_fee_paid(player) -> bool:
    return (
        player.condition == "treatment"
        and player.round_number > C.NUM_TRAINING_ROUNDS
        and player.round_type == C.ROUND_TYPE_PAID
        and bool(player.field_maybe_none('pay_for_data'))
    )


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
        r["forecast_bonus_amount"] = self.session.config.get("forecast_bonus_amount", 1)
        r["belief_bonus_amount"] = self.session.config.get("belief_bonus_amount", 1)
        r["condition"] = self.participant.vars.get("condition", "treatment")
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
    subsession.training = subsession.round_number <= C.NUM_TRAINING_ROUNDS
    if subsession.round_number == 1:
        condition_cycle = itertools.cycle(C.CONDITION_PATTERN)
        for participant in subsession.session.get_participants():
            condition = participant.vars.get("condition")
            if condition is None:
                condition = next(condition_cycle)
                participant.vars["condition"] = condition
            participant.vars.setdefault("cumulative_bonuses", cu(0))
            participant.vars["round_types"] = build_round_schedule(condition)
            participant.vars["paid_round_order"] = participant.vars["round_types"][
                C.NUM_TRAINING_ROUNDS :
            ]
            payable = random.choice(
                range(C.NUM_TRAINING_ROUNDS + 1, C.NUM_ROUNDS + 1)
            )
            participant.vars["payable_round"] = payable
    for p in subsession.get_players():
        p.inner_round_number = subsession.round_number
        participant = p.participant
        round_types = participant.vars.get(
            "round_types", [C.ROUND_TYPE_TRAINING] * C.NUM_ROUNDS
        )
        p.session_name = ""
        p.condition = participant.vars.get("condition", "treatment")
        p.payable_round = participant.vars.get("payable_round", 3)
        p.round_type = (
            round_types[subsession.round_number - 1]
            if round_types
            else C.ROUND_TYPE_TRAINING
        )
        p.data_available = compute_data_available(p)
        p.investment_payoff = cu(0)
        p.cumulative_bonuses = cu(participant.vars.get("cumulative_bonuses", cu(0)))
        p.trade_payoff = cu(0)
        p.block_order = ""


class C(BaseConstants):
    NAME_IN_URL = "main"
    PLAYERS_PER_GROUP = None
    NUM_TRAINING_ROUNDS = 2
    NUM_PAID_ROUNDS = 12
    NUM_ROUNDS = NUM_TRAINING_ROUNDS + NUM_PAID_ROUNDS
    ROUND_TYPE_TRAINING = "training"
    ROUND_TYPE_PAID = "paid_data"
    ROUND_TYPE_FREE = "free_data"
    # Exact number of paid-data days each treatment participant faces among the
    # NUM_PAID_ROUNDS rounds; the rest are free-data days (6 paid + 6 free of
    # the 12). The order is shuffled independently per participant.
    NUM_PAID_DATA_ROUNDS = NUM_PAID_ROUNDS // 2
    # To reintroduce control participants, add "control" entries to this list
    # (e.g. ["control", "treatment", "treatment", "treatment"]). Currently
    # every participant is assigned to treatment (zero control participants).
    CONDITION_PATTERN = ["treatment"]


class Subsession(BaseSubsession):
    training = models.BooleanField()


class Group(BaseGroup):
    pass


class Player(BasePlayer):
    inner_round_number = models.IntegerField()
    session_name = models.StringField()
    condition = models.StringField()
    block_order = models.LongStringField(blank=True)
    trade_payoff = models.CurrencyField()

    payable_round = models.IntegerField()
    data_available = models.BooleanField()
    pay_for_data = models.BooleanField(
        choices=[[True, "Yes, purchase access"], [False, "No, do not purchase"]],
        widget=widgets.RadioSelect,
        label="",
    )
    ack_brokerage_fee = models.BooleanField(widget=widgets.CheckboxInput, label="")
    round_type = models.StringField()
    investment_amount = models.FloatField(min=0, label="Amount to invest (E$)")
    return_forecast = models.FloatField(
        min=-20, max=50, label="Forecast for next return (%)"
    ) # 3 standard deviation CI
    forecast_confidence = models.IntegerField(
        label="How confident are you in your forecast?",
        choices=[
            [1, "1 – Not confident"],
            [2, "2"],
            [3, "3"],
            [4, "4"],
            [5, "5 – Very confident"],
        ],
        widget=widgets.RadioSelectHorizontal,
    )
    imbalance_informative = models.BooleanField(
        label="Do you think the order-flow imbalance is informative about the next return?",
        choices=[[True, "Yes, informative"], [False, "No, not informative"]],
        widget=widgets.RadioSelect,
    )
    telemetry_payload = models.LongStringField(blank=True)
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
        if player.condition != "treatment":
            return []
        if player.round_number <= C.NUM_TRAINING_ROUNDS:
            return []
        return ["pay_for_data"]

    @staticmethod
    def is_displayed(player: Player):
        return bool(DataFeeDecision.get_form_fields(player))

    @staticmethod
    def js_vars(player: Player):
        # The paid/free draw is already fixed for this round (drawn independently
        # at session creation). It is passed to the client so the reveal
        # animation can show the true outcome after the participant confirms
        # their purchase choice.
        return dict(
            is_paid_day=player.round_type == C.ROUND_TYPE_PAID,
            fee_amount=player.session.config.get("fee_amount", 4),
        )

    @staticmethod
    def vars_for_template(player: Player):
        return dict(
            fee_amount=player.session.config.get("fee_amount", 4),
        )

    @staticmethod
    def before_next_page(player: Player, timeout_happened):
        player.data_available = compute_data_available(player)


def investment_amount_max(player):
    endowment = player.session.config.get("endowment", 100)
    fee_amount = player.session.config.get("fee_amount", 4)
    fee_paid = data_fee_paid(player)
    return (endowment - fee_amount) if fee_paid else endowment


class Trade(Page):
    form_model = "player"
    form_fields = [
        "investment_amount",
        "return_forecast",
        "forecast_confidence",
        "telemetry_payload",
    ]
    instructions = True

    @staticmethod
    def get_form_fields(player: Player):
        fields = [
            "investment_amount",
            "return_forecast",
            "forecast_confidence",
            "telemetry_payload",
        ]
        # Only ask the informativeness belief when the participant sees the data.
        if player.data_available:
            fields.append("imbalance_informative")
        return fields
    @staticmethod
    def js_vars(player: Player):

        return dict(has_access= bool(player.data_available))
    def before_next_page(player, timeout_happened):
        # player=self.player
        print("WE ARE IN PAYOFF CALCULATION!!!!")
        print("*" * 20)
        training_round = player.round_number <= C.NUM_TRAINING_ROUNDS
        player.data_available = compute_data_available(player)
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

        data_fee = fee_amount if data_fee_paid(player) else 0
        fee_total = data_fee
        fee_paid = data_fee > 0
        max_invest = (endowment - fee_amount) if fee_paid else endowment
        invest = player.investment_amount or 0
        invest = max(0, min(invest, max_invest))
        cash = endowment - invest

        if realized_return is None:
            wealth = endowment  # fallback if no data
        else:
            wealth = cash + invest * (1 + realized_return / 100)

        # Belief bonus: paid only when the participant saw the data and correctly
        # judged whether the imbalance was informative this round.
        belief_bonus = 0
        player_guess = player.field_maybe_none("imbalance_informative")
        if (
            informative_flag is not None
            and player_guess is not None
            and player.data_available
            and bool(player_guess) == bool(informative_flag)
        ):
            belief_bonus = player.session.config.get("belief_bonus_amount", 1)

        forecast_bonus = 0
        player_forecast = player.field_maybe_none("return_forecast")
        if realized_return is not None and player_forecast is not None:
            # ±5% band — must match the feedback display and the instructions.
            if abs(player_forecast - realized_return) <= 5:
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
        seed = get_round_seed(player)
        chart_filename = get_chart_filename(player.round_number, has_access, seed)
        chart_path = f"paths/{chart_filename}" if chart_filename else None
        training_round = player.round_number <= C.NUM_TRAINING_ROUNDS
        fee_paid = data_fee_paid(player)
        fee_amount = player.session.config.get("fee_amount", 4)
        endowment = player.session.config.get("endowment", 100)
        max_invest = (endowment - fee_amount) if fee_paid else endowment
        return dict(
            chart_path=chart_path,
            chart_filename=chart_filename,
            has_access=has_access,
            training_round=training_round,
            had_choice=player.condition == "treatment"
            and player.round_number > C.NUM_TRAINING_ROUNDS,
            paid_for_data=(
                player.pay_for_data
                if player.condition == "treatment"
                and player.round_number > C.NUM_TRAINING_ROUNDS
                else None
            ),
            condition=player.condition,
            round_type=player.round_type,
            data_available=player.data_available,
            round_to_display=(
                player.round_number
                if training_round
                else player.round_number - C.NUM_TRAINING_ROUNDS
            ),
            paid_rounds=C.NUM_PAID_ROUNDS,
            max_invest=max_invest,
            fee_paid=fee_paid,
            fee_amount=fee_amount,
            endowment=endowment,
            show_imbalance_question=has_access,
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
        training_round = player.round_number <= C.NUM_TRAINING_ROUNDS
        fee_amount = player.session.config.get("fee_amount", 4)
        data_fee = fee_amount if data_fee_paid(player) else 0
        fee_total = data_fee

        realized_return = player.field_maybe_none("realized_return")
        return_forecast = player.field_maybe_none("return_forecast")
        forecast_confidence = player.field_maybe_none("forecast_confidence")
        investment_amount = player.field_maybe_none("investment_amount")
        round_payoff = player.field_maybe_none("round_payoff")
        investment_payoff = player.field_maybe_none("investment_payoff")
        imbalance_informative = player.field_maybe_none("imbalance_informative")
        imbalance_was_informative = player.field_maybe_none("imbalance_was_informative")
        confidence_labels = {
            1: "Not at all confident",
            2: "Slightly confident",
            3: "Moderately confident",
            4: "Very confident",
            5: "Extremely confident",
        }
        forecast_confidence_label = confidence_labels.get(forecast_confidence)

        forecast_within_band = (
            abs(return_forecast - realized_return) <= 5
            if (realized_return is not None and return_forecast is not None)
            else None
        )
        forecast_label = "Yes" if forecast_within_band else "No"
        forecast_bonus_display = (
            player.session.config.get("forecast_bonus_amount", 1)
            if forecast_within_band
            else 0
        )
        imbalance_label = (
            ("Yes" if imbalance_was_informative else "No")
            if imbalance_was_informative is not None
            else None
        )
        belief_correct = (
            imbalance_was_informative is not None
            and imbalance_informative is not None
            and has_access
            and bool(imbalance_informative) == bool(imbalance_was_informative)
        )
        belief_bonus_display = (
            player.session.config.get("belief_bonus_amount", 1) if belief_correct else 0
        )
        round_to_display = (
            player.round_number
            if training_round
            else player.round_number - C.NUM_TRAINING_ROUNDS
        )
        cumulative_bonuses = player.field_maybe_none("cumulative_bonuses") or cu(0)

        return dict(
            training_round=training_round,
            investment_amount=investment_amount,
            return_forecast=return_forecast,
            forecast_confidence=forecast_confidence,
            forecast_confidence_label=forecast_confidence_label,
            imbalance_informative=imbalance_informative,
            imbalance_was_informative=imbalance_was_informative,
            imbalance_label=imbalance_label,
            realized_return=realized_return,
            round_payoff=round_payoff,
            data_fee=data_fee,
            fee_total=fee_total,
            has_access=has_access,
            forecast_within_band=forecast_within_band,
            forecast_label=forecast_label,
            forecast_bonus_display=forecast_bonus_display,
            belief_bonus_display=belief_bonus_display,
            round_to_display=round_to_display,
            endowment=player.session.config.get("endowment", 100),
            round_type=player.round_type,
            cumulative_bonuses=cumulative_bonuses,
            investment_payoff=investment_payoff,
        )


class wtpPage2(SurveyJSPage):
    template_name = "main/wtpPage.html"


page_sequence = [
    DataFeeDecision,
    Trade,
    RoundFeedback,
]
