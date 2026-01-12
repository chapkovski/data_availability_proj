import json
import csv
import random
from pathlib import Path

from otree.api import Currency as cu, Submission, Bot
from . import *


QUIZ_ANSWERS = Path(__file__).resolve().parent.parent / "data" / "fin_quiz_answers.csv"


def load_quiz_answers():
    answers = {}
    with QUIZ_ANSWERS.open() as f:
        reader = csv.DictReader(f)
        for row in reader:
            answers[row["variable_name"]] = row["correct_answer"]
    return answers


class PlayerBot(Bot):
    def play_round(self):


        yield Submission(HoltLaury, dict(hl_switch_point=5), check_html=False)

        # Literacy quiz with correct answers to exercise payoff calc
        quiz_answers = load_quiz_answers()
        randomized_answers = quiz_answers
        yield Submission(
            literacyQuiz,
            dict(surveyResults=json.dumps(randomized_answers), ),
            check_html=False,
        )

        # Demographics (randomized survey payload)
        demo_payload = {
            "gender": random.choice(["Male", "Female", "Other"]),
            "age": random.randint(18, 70),
            "nationality": random.choice(["USA", "Canada", "Other"]),
            "education": random.choice(["High school", "College", "Graduate"]),
            "study_major": random.choice(["Economics", "Finance", "Other"]),
            "course_financial": random.choice([True, False]),
            "experiment_before": random.choice([True, False]),
            "trading_experience": random.choice([True, False]),
            "online_trading_experience": random.choice([True, False]),
            "trading_frequency": random.choice(["Daily", "Weekly", "Monthly"]),
            "portfolio_frequency": random.choice(["Daily", "Weekly", "Monthly"]),
            "asset_class": random.choice(["Stocks", "Bonds", "Crypto"]),
            "use_leverage": random.choice([True, False]),
            "purpose": "Test purpose text",
            "difficulty": "No issues",
        }
        yield Submission(
            Demographics,
            dict(surveyResults=json.dumps(demo_payload)),
            check_html=False,
        )

        # Payoff page: verify aggregation
        yield Payoff
        fee_per_correct = self.session.config.get('fee_per_correct_answer', 1)
        
        
        
        trade_payoff = self.participant.vars.get('payoff_for_trade', cu(0))
        cumulative_bonuses = self.participant.vars.get('cumulative_bonuses', cu(0))
        expected_hl = self.participant.vars.get('payoff_for_holt_laury', cu(0))
        payoff_for_quiz = self.participant.vars.get('payoff_for_quiz', cu(0))
        total_expected = trade_payoff + cumulative_bonuses + payoff_for_quiz + cu(expected_hl)
        print(f'components: trade {trade_payoff}, bonuses {cumulative_bonuses}, quiz {payoff_for_quiz}, holt laury {cu(expected_hl)}   ')
        print("Expected total payoff:", total_expected)
        print("Participant total bonus:", self.participant.vars['total_bonus'])
        
        assert self.participant.vars['total_bonus'] == total_expected
        assert self.player.payoff == total_expected
        yield CommentPage, dict(open_comment="No comments from bot")

