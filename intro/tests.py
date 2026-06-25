import json
from otree.api import Bot, Submission
from . import *


class PlayerBot(Bot):
    def play_round(self):
        # Consent
        yield Consent, dict(consent=True)

        # Instructions (no form)
        yield Instructions

        # Comprehension (SurveyJS; submit via hidden field)
        condition = self.participant.vars.get("condition", "treatment")
        survey_payload = {
            "informativeness": "It is informative in some rounds and uninformative in others.",
            "forecast": "When it is within ±5% of the realized stock return.",
            "endowment": "It remains in cash and stays unchanged.",
            "attention_check": "third_option",
            "paid_rounds": "One paid day is randomly selected; bonuses accumulate across paid days.",
        }
        if condition == "treatment":
            survey_payload.update(
                {
                    "data_fee_block": "correct_datafee",
                    "brokerage_fee_block": "correct_brokerfee",
                }
            )
        yield Submission(
            comprehensionQuestions,
            dict(surveyResults=json.dumps(survey_payload)),
            check_html=False,
        )

        # Self assessment
        yield selfAssessment, dict(self_assesment=5)
