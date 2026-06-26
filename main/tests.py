import random
from otree.api import Currency as cu, SubmissionMustFail, Bot, Submission
from . import *


class PlayerBot(Bot):
    def play_round(self):
        pay_for_data = random.choice([True, False])
        if (
            self.player.condition == "treatment"
            and self.round_number > C.NUM_TRAINING_ROUNDS
        ):
            yield DataFeeDecision, dict(pay_for_data=pay_for_data)

        # Trading decision
        fee_paid = data_fee_paid(self.player)
        fee_amount = self.session.config.get('fee_amount', 4)
        endowment = self.session.config.get('endowment', 100)
        max_invest = (endowment - fee_amount) if fee_paid else endowment
        invest = random.randint(0, int(max_invest))

        form_data = dict(
            investment_amount=invest,
            return_forecast=random.randint(-20, 20),
            forecast_confidence=random.randint(1, 5),
        )
        # The informativeness belief is asked only when data is visible.
        if self.player.data_available:
            form_data['imbalance_informative'] = random.choice([True, False])
        yield Trade, form_data

        # Feedback page has no form
        yield RoundFeedback

        # After final day, ensure payoff was stored and payable day is in paid window
        if self.round_number == C.NUM_ROUNDS:
            payable = self.participant.vars.get('payable_round')
            trade_payoff = self.participant.vars.get('payoff_for_trade')
            assert payable is not None and C.NUM_TRAINING_ROUNDS + 1 <= payable <= C.NUM_ROUNDS
            assert trade_payoff is not None
