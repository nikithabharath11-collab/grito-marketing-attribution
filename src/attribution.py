"""Data-driven attribution models (Markov chain removal effect, Shapley value).

Inputs are produced in SQL (sql/04_markov_inputs.sql):
  int_markov_transitions(from_state, to_state, n)
  int_channel_sets(channel_set, n_channels, journeys, conversions, revenue_usd)
"""
from __future__ import annotations
import itertools, math
import numpy as np
import pandas as pd

START, CONV, NULL = "(start)", "(conversion)", "(null)"


def _conversion_probability(P: pd.DataFrame, removed: str | None = None) -> float:
    """P(reach CONV from START) in an absorbing Markov chain.
    Removing a channel sends all traffic that would enter it to NULL."""
    P = P.copy()
    if removed is not None:
        P[NULL] = P[NULL] + P[removed]
        P[removed] = 0.0
        P.loc[removed, :] = 0.0
        P.loc[removed, NULL] = 1.0
    transient = [s for s in P.index if s not in (CONV, NULL)]
    Q = P.loc[transient, transient].to_numpy()
    R = P.loc[transient, CONV].to_numpy()
    # absorption probabilities  x = (I - Q)^-1 R
    x = np.linalg.solve(np.eye(len(transient)) - Q, R)
    return float(x[transient.index(START)])


def markov_attribution(transitions: pd.DataFrame, total_conversions: float, total_revenue: float) -> pd.DataFrame:
    states = sorted(set(transitions.from_state) | set(transitions.to_state))
    counts = transitions.pivot_table(index="from_state", columns="to_state", values="n",
                                     aggfunc="sum", fill_value=0).reindex(index=states, columns=states, fill_value=0)
    P = counts.div(counts.sum(axis=1).replace(0, 1), axis=0).astype(float)
    for s in (CONV, NULL):            # absorbing states
        P.loc[s, :] = 0.0
        P.loc[s, s] = 1.0
    base = _conversion_probability(P)
    channels = [s for s in states if s not in (START, CONV, NULL)]
    rows = []
    for ch in channels:
        p_without = _conversion_probability(P, removed=ch)
        rows.append({"channel": ch, "p_conv_without": p_without,
                     "removal_effect": 1 - p_without / base})
    df = pd.DataFrame(rows)
    df["share"] = df.removal_effect / df.removal_effect.sum()
    df["conv_markov"] = df.share * total_conversions
    df["rev_markov"] = df.share * total_revenue
    df.attrs["base_conversion_probability"] = base
    return df.sort_values("conv_markov", ascending=False).reset_index(drop=True)


def shapley_attribution(channel_sets: pd.DataFrame, value_col: str) -> pd.Series:
    """Shapley value with characteristic function v(S) = sum of value over journeys whose
    channel set is a subset of S (Zhao et al., 2018, 'Shapley Value Methods for Attribution
    Modeling in Online Advertising'). Exact computation over all coalitions."""
    sets = {frozenset(s.split("|")): v for s, v in zip(channel_sets.channel_set, channel_sets[value_col])}
    players = sorted(set().union(*sets.keys()))
    n = len(players)
    v_cache: dict[frozenset, float] = {}

    def v(S: frozenset) -> float:
        if S not in v_cache:
            v_cache[S] = sum(val for T, val in sets.items() if T <= S)
        return v_cache[S]

    phi = {}
    for i in players:
        others = [p for p in players if p != i]
        total = 0.0
        for k in range(len(others) + 1):
            w = math.factorial(k) * math.factorial(n - k - 1) / math.factorial(n)
            for S in itertools.combinations(others, k):
                S = frozenset(S)
                total += w * (v(S | {i}) - v(S))
        phi[i] = total
    return pd.Series(phi).sort_values(ascending=False)
