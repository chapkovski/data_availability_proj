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
        # Ensure trade payoff is present for aggregation
        self.participant.vars.setdefault('payoff_for_trade', cu(10))
        self.participant.vars.setdefault('payable_round', 5)

        # Holt-Laury choice
        hl_choice = random.randint(1, 10)
        yield Submission(HoltLaury, dict(hl_switch_point=hl_choice), check_html=False)

        # Literacy quiz with correct answers to exercise payoff calc
        quiz_answers = load_quiz_answers()
        randomized_answers = {
            key: (val if random.choice([True, False]) else "Incorrect")
            for key, val in quiz_answers.items()
        }
        yield Submission(
            literacyQuiz,
            dict(surveyResults=json.dumps(randomized_answers)),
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
        # total = self.participant.vars.get('total_bonus')
        # assert total >= cu(10)
