"""Streaming plan: which pickups, on which days and for whom, to spend the
acquisitions left in this matchup.

Compare two greedy paths starting from different pickups. Each acquisition
is tried on the first playable day, keeping the outgoing player's earlier
games. The second path uses a shortlist to bound the cost of replaying history.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

from fantasy.analysis.context import Context
from fantasy.analysis.matchup import SideProjection, category_outlook, matchup_outlook, project_side
from fantasy.analysis.schedule import game_started
from fantasy.analysis.simulator import playable_from
from fantasy.espn.constants import BENCH_SLOT, C_SLOT, IR_SLOT
from fantasy.models import RosterSpot
from fantasy.timeutil import day_label

# How far down the free agent ranking the plan looks. The ranking is by
# general value; the player who swings this matchup's open categories is
# often a specialist further down. Replayed over a month of snapshots, 60
# found a better plan on one day in four and 100 added nothing more.
CANDIDATES = 60
DROPPABLE = 3
# A pickup has to add this many expected categories to be worth one of the
# limited acquisitions.
MIN_GAIN = 0.03
MIN_WIN_GAIN = 0.005  # half a percentage point
SHORTLIST = 15

Window = tuple[date | None, date | None]


def _first_game_day(ctx: Context, player_id: int, earliest: date | None) -> date | None:
    team_id = ctx.snap.players[player_id].pro_team_id
    for sp in ctx.sps:
        day = ctx.calendar.date_of(sp)
        if day is None or (earliest and day < earliest):
            continue
        for game in ctx.calendar.by_sp.get(sp, []):
            if team_id in (game.home_id, game.away_id) and not game_started(game, ctx.now):
                return day
    return None


def _active(windows: dict[int, Window], pid: int, day: date) -> bool:
    start, end = windows.get(pid, (None, None))
    return (start is None or start <= day) and (end is None or end >= day)


def _outlook(ctx: Context, side: SideProjection, theirs: SideProjection) -> tuple[dict, dict]:
    projected = [
        o
        for c in ctx.snap.league.categories
        if (o := category_outlook(c, side, theirs)) is not None
    ]
    return matchup_outlook(projected), {o["cat"]: o["p_win"] for o in projected}


def plan_streams(
    ctx: Context,
    mine: SideProjection,
    theirs: SideProjection,
    free_agent_ids: list[int],
    acquisitions_left: int,
    candidates: int = CANDIDATES,
    *,
    objective: str = "expected_wins",
) -> dict:
    if objective not in ("expected_wins", "p_win_matchup"):
        raise ValueError(f"Unknown streaming objective: {objective}")
    pool = [pid for pid in free_agent_ids[:candidates] if pid in ctx.snap.players]
    days = {
        pid: _first_game_day(ctx, pid, playable_from(ctx.snap.players[pid], ctx)) for pid in pool
    }
    primary, ranked = _search(ctx, mine, theirs, days, acquisitions_left, objective)
    if acquisitions_left < 2 or len(ranked) < 2 or not primary["steps"]:
        return primary
    # Try a different opening, allowing the best pickup again on subsequent turns.
    shortlist = {pid: days[pid] for pid in ranked[:SHORTLIST]}
    alternative, _ = _search(
        ctx, mine, theirs, shortlist, acquisitions_left, objective, opening=ranked[1]
    )
    return max((primary, alternative), key=lambda plan: plan["final"][objective])


def _search(
    ctx: Context,
    mine: SideProjection,
    theirs: SideProjection,
    days: dict[int, date | None],
    acquisitions_left: int,
    objective: str,
    opening: int | None = None,
) -> tuple[dict, list[int]]:
    threshold = MIN_GAIN if objective == "expected_wins" else MIN_WIN_GAIN
    first_scores: dict[int, float] = {}
    team = mine.team
    players = ctx.snap.players
    c_limit = ctx.snap.league.c_limit
    ir_ids = [s.player_id for s in team.roster if s.slot_id == IR_SLOT]
    members = [s.player_id for s in team.roster if s.slot_id != IR_SLOT]
    droppable = sorted(members, key=lambda pid: ctx.values.get(pid, 0.0))[:DROPPABLE]
    droppable_start = list(droppable)
    windows: dict[int, Window] = {}
    base, base_p = _outlook(ctx, mine, theirs)
    current, current_p = base, base_p
    current_side = mine
    pool = list(days)
    steps = []
    added: set[int] = set()

    def center(pid: int) -> int:
        return int(C_SLOT in players[pid].eligible_slots)

    initial_centers = sum(map(center, members + ir_ids))
    center_changes: list[tuple[date, int]] = []

    def fits_centers(day: date, delta: int) -> bool:
        # A new pickup can precede moves already chosen for later in the week.
        if delta <= 0:
            return True
        count = initial_centers
        for when, change in sorted([*center_changes, (day, delta)], key=lambda item: item[0]):
            count += change
            if when >= day and change > 0 and count > c_limit:
                return False
        return True

    def project(roster_ids: list[int], plan_windows: dict[int, Window]) -> SideProjection:
        roster = [RosterSpot(pid, BENCH_SLOT) for pid in roster_ids]
        roster += [RosterSpot(pid, IR_SLOT) for pid in ir_ids]
        return project_side(
            ctx, replace(team, roster=roster), mine.side, elapsed=mine.elapsed, windows=plan_windows
        )

    for _ in range(max(0, acquisitions_left)):
        best = None
        for fa_id in pool:
            if not steps and opening is not None and fa_id != opening:
                continue
            day = days[fa_id]
            if day is None:
                continue
            for drop_id in droppable:
                if not _active(windows, drop_id, day) or windows.get(drop_id, (None,))[0] == day:
                    continue
                if not fits_centers(day, center(fa_id) - center(drop_id)):
                    continue
                trial = dict(windows)
                trial[drop_id] = (windows.get(drop_id, (None, None))[0], day - timedelta(days=1))
                trial[fa_id] = (day, None)
                side = project(members + [fa_id], trial)
                outlook, p_by_cat = _outlook(ctx, side, theirs)
                gain = outlook[objective] - current[objective]
                if not steps:
                    first_scores[fa_id] = max(first_scores.get(fa_id, gain), gain)
                if best is None or gain > best[0]:
                    best = (gain, fa_id, drop_id, day, trial, side, outlook, p_by_cat)
        if best is None or best[0] < threshold:
            break
        gain, fa_id, drop_id, day, trial, side, outlook, p_by_cat = best
        steps.append(
            {
                "day": day_label(day),
                "date": day.isoformat(),
                "add": players[fa_id].name,
                "add_id": fa_id,
                "add_team": players[fa_id].pro_team,
                "waiver": players[fa_id].pool_status == "WAIVERS",
                "drop": players[drop_id].name,
                "drop_id": drop_id,
                "drop_is_streamer": drop_id in added,
                "gain": outlook["expected_wins"] - current["expected_wins"],
                "expected_after": outlook["expected_wins"],
                "p_win_after": outlook["p_win_matchup"],
                "usable_games_added": side.usable_remaining - current_side.usable_remaining,
            }
        )
        center_changes.append((day, center(fa_id) - center(drop_id)))
        members.append(fa_id)
        added.add(fa_id)
        droppable.remove(drop_id)  # his spot is gone; he can't be dropped twice
        droppable.append(fa_id)
        windows = trial
        pool.remove(fa_id)
        current, current_p, current_side = outlook, p_by_cat, side

    ordered = sorted(steps, key=lambda step: step["date"])
    if ordered != steps:
        # Attribute gains in execution order, keeping the original search objective.
        replay: dict[int, Window] = {}
        previous, previous_side = base, mine
        for step in ordered:
            day = date.fromisoformat(step["date"])
            drop_id, fa_id = step["drop_id"], step["add_id"]
            replay[drop_id] = (replay.get(drop_id, (None, None))[0], day - timedelta(days=1))
            replay[fa_id] = (day, None)
            # Preserve the optimizer's tie-breaking order for equal-value players.
            roster_ids = [pid for pid in members if pid not in added or pid in replay]
            side = project(roster_ids, replay)
            outlook, _ = _outlook(ctx, side, theirs)
            step.update(
                gain=outlook["expected_wins"] - previous["expected_wins"],
                expected_after=outlook["expected_wins"],
                p_win_after=outlook["p_win_matchup"],
                usable_games_added=side.usable_remaining - previous_side.usable_remaining,
            )
            previous, previous_side = outlook, side
    steps = ordered
    for step in steps:
        # The next thing to do: the earliest pickups of the plan.
        step["next"] = step["date"] == steps[0]["date"]
    return {
        "objective": objective,
        "base": base,
        "final": current,
        "steps": steps,
        "acquisitions_left": acquisitions_left,
        "droppable": [players[pid].name for pid in droppable_start],
        "usable_before": mine.usable_remaining,
        "usable_after": current_side.usable_remaining,
        "categories": [
            {"cat": cat, "before": base_p[cat], "after": current_p.get(cat, base_p[cat])}
            for cat in base_p
        ],
    }, sorted(first_scores, key=first_scores.get, reverse=True)
