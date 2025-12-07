from otree.api import Bot, Submission
from . import *


class PlayerBot(Bot):
    def play_round(self):
        # Consent
        yield Consent, dict(consent=True)

        # Instructions (no form)
        yield Instructions

        # Comprehension (SurveyJS; submit via hidden field)
        yield Submission(comprehensionQuestions, {}, check_html=False)

        # Self assessment
        yield selfAssessment, dict(self_assesment=5)
