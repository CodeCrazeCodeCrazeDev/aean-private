"""Structured action vocabulary.

The policy never emits free text in the environment loop -- it emits one of
a finite set of action types plus continuous parameters. This makes search
tractable and decisions auditable.
"""

from enum import IntEnum


class ActionType(IntEnum):
    PRICE = 0        # set price          params: [new_price_mult, -, -, -]
    BUILD = 1        # invest in product  params: [budget_frac, -, -, -]
    BUY = 2          # acquire capability params: [budget_frac, -, -, -]
    HIRE = 3         # grow team          params: [headcount_frac, -, -, -]
    FIRE = 4         # shrink team        params: [headcount_frac, -, -, -]
    RAISE = 5        # raise capital      params: [amount_frac, dilution, -, -]
    SPEND = 6        # growth/marketing   params: [budget_frac, -, -, -]
    PARTNER = 7      # distribution deal  params: [channel_strength, -, -, -]
    PIVOT = 8        # change market      params: [target_segment, -, -, -]
    KILL = 9         # shut down          params: [-, -, -, -]
    WAIT = 10        # do nothing         params: [-, -, -, -]


ACTION_NAMES = [a.name.lower() for a in ActionType]
N_ACTION_TYPES = len(ActionType)
N_ACTION_PARAMS = 4
