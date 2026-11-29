"""Train and replay a small long-or-cash allocation policy."""

import numpy as np


def _episode(trend, returns, table, cost, *, learn=False, rate=0.0, discount=0.0):
    position = 0
    total = 1.0
    for index in range(len(returns)):
        state = (int(trend[index] > 0), position)
        # Observe both actions on the historical tape without using later data in the state.
        if learn:
            previous = table.copy()
            for held in (0, 1):
                training_state = state[0], held
                for action in (0, 1):
                    reward = action * returns[index] - cost * abs(action - held)
                    future = previous[int(trend[index + 1] > 0), action].max() if index + 1 < len(returns) else 0.0
                    table[training_state][action] += rate * (
                        reward + discount * future - previous[training_state][action]
                    )
        action = int(table[state].argmax())
        total *= 1 + action * returns[index] - cost * abs(action - position)
        position = action
    return float(total - 1)


def fit_policy(train, validation, settings, cost):
    """Use training for updates and validation for discount selection."""
    candidates = []
    train_trend, train_returns = train
    valid_trend, valid_returns = validation
    for discount in settings["discounts"]:
        table = np.zeros((2, 2, 2))
        for _ in range(settings["epochs"]):
            _episode(
                train_trend, train_returns, table, cost, learn=True, rate=settings["learning_rate"], discount=discount
            )
        candidates.append((_episode(valid_trend, valid_returns, table, cost), discount, table))
    score, discount, table = max(candidates, key=lambda candidate: candidate[0])
    return table, {"q_values": table.tolist(), "discount": discount, "validation_return": score}


def allocations(trend, table):
    """Return frozen actions for chronologically ordered observations."""
    position = 0
    values = []
    for indicator in trend:
        position = int(table[int(indicator > 0), position].argmax())
        values.append(position)
    return values
