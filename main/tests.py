import random
from otree.api import Currency as cu, SubmissionMustFail, Bot, Submission
from . import *


class PlayerBot(Bot):
    def play_round(self):
        # Block intro appears at start of each paid block
        if self.round_number in [3, 7, 11]:
            yield BlockIntro

        # Data access choice / acknowledgement
        pay_for_data = random.choice([True, False])
        if self.player.round_type == 'optional_data_fee':
            yield DataFeeDecision, dict(pay_for_data=pay_for_data)
        else:
            yield DataFeeDecision, dict(ack_brokerage_fee=True)

        # Trading decision
        fee_paid = (
            self.round_number <= 2
            or self.player.round_type == 'brokerage_fee'
            or (self.player.round_type == 'optional_data_fee' and pay_for_data)
        )
        fee_amount = self.session.config.get('fee_amount', 4)
        endowment = self.session.config.get('endowment', 100)
        max_invest = (endowment - fee_amount) if fee_paid else endowment
        invest = random.randint(0, int(max_invest))

        form_data = dict(
            investment_amount=invest,
            return_forecast=random.randint(-20, 20),
        )
        # Imbalance question is shown when data is available
        show_imbalance = fee_paid
        if show_imbalance:
            form_data['imbalance_informative'] = random.choice([True, False])
        yield Trade, form_data

        # Feedback page has no form
        yield RoundFeedback

        # After final day, ensure payoff was stored and payable day is in paid window
        if self.round_number == C.NUM_ROUNDS:
            payable = self.participant.vars.get('payable_round')
            trade_payoff = self.participant.vars.get('payoff_for_trade')
            assert payable is not None and 3 <= payable <= C.NUM_ROUNDS
            assert trade_payoff is not None
