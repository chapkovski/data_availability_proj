from otree.api import Currency as cu, SubmissionMustFail, Bot, Submission
from . import *


class PlayerBot(Bot):
    def play_round(self):
        # Block intro appears at start of each paid block
        if self.round_number in [3, 7, 11]:
            yield BlockIntro

        # Data access choice / acknowledgement
        if self.player.round_type == 'optional_data_fee':
            yield DataFeeDecision, dict(pay_for_data=True)
        else:
            yield DataFeeDecision, dict(ack_brokerage_fee=True)

        # Trading decision
        form_data = dict(
            investment_amount=50,
            return_forecast=10,
        )
        # Imbalance question is shown when data is available
        show_imbalance = (
            self.round_number <= 2
            or self.player.round_type == 'brokerage_fee'
            or (self.player.round_type == 'optional_data_fee' and self.player.pay_for_data)
        )
        if show_imbalance:
            form_data['imbalance_informative'] = True
        yield Trade, form_data

        # Feedback page has no form
        yield RoundFeedback

        # After final day, ensure payoff was stored and payable day is in paid window
        if self.round_number == C.NUM_ROUNDS:
            payable = self.participant.vars.get('payable_round')
            trade_payoff = self.participant.vars.get('payoff_for_trade')
            assert payable is not None and 3 <= payable <= C.NUM_ROUNDS
            assert trade_payoff is not None
