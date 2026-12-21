"""Simulate category margins with correlated player-game shocks."""

from collections import Counter
from math import sqrt
from random import Random
from statistics import fmean

from fantasy.analysis.context import Context
from fantasy.analysis.matchup import SideProjection
from fantasy.analysis.stats import CAT_FIELDS, PCT_FIELDS, REVERSE_CATS
from fantasy.models import StatLine


def _impact(line: StatLine, cat: str, rate: float) -> float:
    if cat in PCT_FIELDS:
        made, attempts = PCT_FIELDS[cat]
        return getattr(line, made) - rate * getattr(line, attempts)
    value = getattr(line, CAT_FIELDS[cat])
    return -value if cat in REVERSE_CATS else value


def simulate_matchup(
    ctx: Context,
    mine: SideProjection,
    theirs: SideProjection,
    projected: list[dict],
    trials: int = 2000,
) -> dict | None:
    """Resample whole box scores to keep within-game correlations.

    Center on each player's own history and scale summed deviations to the
    existing margin SDs. Blend in independent noise for sparse histories.
    """
    if not projected or trials <= 0 or any(r["edge"] is None for r in projected):
        return None
    rng = Random(21)
    n = len(projected)
    variance = [0.0] * n
    samples = []
    scheduled = 0
    for side, key, sign in ((mine, "me", 1), (theirs, "opp", -1)):
        starts = Counter(pid for plan in side.remaining_plans for pid in plan.started)
        scheduled += sum(starts.values())
        for pid, count in starts.items():
            games = [
                g
                for g in ctx.snap.players[pid].games
                if g.played and g.sp < ctx.snap.league.scoring_period
            ]
            if len(games) < 3:
                continue
            columns = []
            for i, row in enumerate(projected):
                values = [_impact(g.line, row["cat"], row[key]) for g in games]
                mean = fmean(values)
                centered = [sign * (value - mean) for value in values]
                variance[i] += count * fmean(x * x for x in centered)
                columns.append(centered)
            samples.extend([list(zip(*columns, strict=True))] * count)

    # At full coverage reserve 20% of variance for independent shocks.
    weight = 0.8 * len(samples) / max(1, scheduled)
    scales = [(sqrt(weight / v), sqrt(1 - weight)) if v else (0, 1) for v in variance]
    wins = ties = 0
    for _ in range(trials):
        noise = [0.0] * n
        for history in samples:
            for i, value in enumerate(rng.choice(history)):
                noise[i] += value
        score = 0
        for i, row in enumerate(projected):
            shared, independent = scales[i]
            margin = row["edge"] + row["sd"] * (noise[i] * shared + independent * rng.gauss(0, 1))
            score += (margin > 0) - (margin < 0)
        wins += score > 0
        ties += score == 0
    return {
        "trials": trials,
        "p_win": wins / trials,
        "p_tie": ties / trials,
        "sampled_starts": len(samples),
        "starts": scheduled,
    }
