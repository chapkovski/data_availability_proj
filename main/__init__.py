from otree.api import *


doc = """
Your app description
"""


class C(BaseConstants):
    NAME_IN_URL = 'main'
    PLAYERS_PER_GROUP = None
    NUM_ROUNDS = 1


class Subsession(BaseSubsession):
    pass


class Group(BaseGroup):
    pass


class Player(BasePlayer):
    pass


# PAGES
class Consent(Page):
    form_model = 'player'
    form_fields = ['consent']

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == 1

class Instructions(Page):


    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == 1

class  comprehensionQuestions(Page):
    form_model = 'player'
    form_fields = ['comprehension']

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == 1

class Trade(Page):
    form_model = 'player'
    form_fields = ['trade']


class wtpPage(Page):
    form_model = 'player'
    form_fields = ['wtp']

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number in C.WTP_rounds

class nasatlxPage(Page):
    form_model = 'player'
    form_fields = ['nasatlx']

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number in C.WTP_rounds


class literacyQuiz(Page):
    form_model = 'player'
    form_fields = ['literacy']

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == C.NUM_ROUNDS

class Demographics(Page):
    form_model = 'player'
    form_fields = ['age', 'gender', 'education', 'income', 'marital_status', ]

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == C.NUM_ROUNDS




page_sequence = [
    Consent,
    Instructions,
    comprehensionQuestions,
    Trade,
    wtpPage,
    nasatlxPage,
    literacyQuiz,
    Demographics,
]

