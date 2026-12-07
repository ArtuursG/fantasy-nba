"""The daily ChatGPT report: Markdown, same sections in the same order every
day, so a model reading several days of reports can compare them."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

from fantasy.timeutil import day_label, parse_iso

STAT_COLUMNS = [
    ("3PM", "tpm"),
    ("REB", "reb"),
    ("AST", "ast"),
    ("STL", "stl"),
    ("BLK", "blk"),
    ("TO", "to"),
    ("PTS", "pts"),
]
DETAILED_FREE_AGENTS = 15
RANKING_ROUNDS = 13
# Short names for the per-category value columns.
VALUE_LABELS = {
    "PTS": "pV",
    "3PM": "3V",
    "REB": "rV",
    "AST": "aV",
    "STL": "sV",
    "BLK": "bV",
    "FG%": "fg%V",
    "FT%": "ft%V",
    "TO": "toV",
}


def num(value: Any, digits: int = 1) -> str:
    if value is None:
        return "-"
    return f"{round(value, digits) + 0.0:.{digits}f}"


def pct(value: Any) -> str:
    return "-" if value is None else f"{round(value, 3) + 0.0:.3f}"


def signed(value: Any, digits: int = 1) -> str:
    # Adding 0.0 turns a rounded -0.0 into 0.0, so it prints as +0.00.
    return "-" if value is None else f"{round(value, digits) + 0.0:+.{digits}f}"


def table(headers: list[str], rows: Iterable[list[Any]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c).replace("|", "/") for c in row) + " |")
    return lines


def short_time(iso: str | None, tz_name: str) -> str:
    if not iso:
        return "-"
    return parse_iso(iso).astimezone(ZoneInfo(tz_name)).strftime("%Y-%m-%d %H:%M")


def line_text(line: dict | None, with_gp: bool = True) -> str:
    if not line:
        return "no stats"
    parts = []
    if with_gp:
        parts.append(f"{line['gp']:.0f} GP, {line['gs']:.0f} GS")
    parts.append(f"{line['min']:.1f} MIN")
    parts.append(f"{line['fgm']:.1f}/{line['fga']:.1f} FG {pct(line['fg_pct'])}")
    parts.append(f"{line['ftm']:.1f}/{line['fta']:.1f} FT {pct(line['ft_pct'])}")
    parts += [f"{line[key]:.1f} {label}" for label, key in STAT_COLUMNS]
    return " | ".join(parts)


def stats_source(row: dict) -> tuple[dict | None, str]:
    """Season averages, or ESPN's projection (marked *) before any games."""
    if row.get("season") and row["season"]["gp"] > 0:
        return row["season"], ""
    if row.get("projected"):
        return row["projected"], "*"
    return row.get("proj_line"), "*"


def stat_cells(line: dict | None) -> list[str]:
    if not line:
        return ["-"] * (2 + len(STAT_COLUMNS))
    return [pct(line["fg_pct"]), pct(line["ft_pct"])] + [num(line[k]) for _, k in STAT_COLUMNS]


def minutes_list(values: list[float]) -> str:
    return ", ".join(f"{m:.0f}" for m in values) if values else "-"


def rater_text(rater: dict) -> str:
    labels = {"season": "season", "last7": "last 7", "last15": "last 15", "last30": "last 30"}
    parts = []
    for key, label in labels.items():
        item = rater.get(key)
        if item and item.get("rank"):
            rating = f" ({item['rating']:.2f})" if item.get("rating") is not None else ""
            parts.append(f"{label} #{item['rank']}{rating}")
    return ", ".join(parts) if parts else "n/a"


def game_text(game: dict) -> str:
    day = game["date"][5:].replace("-", "/") if game.get("date") else "?"
    started = "S" if game["started"] else "B"
    fg = f"{game['fgm']:.0f}/{game['fga']:.0f}"
    return (
        f"{day} {started} {game['min']:.0f}m {game['pts']:.0f}p {game['reb']:.0f}r "
        f"{game['ast']:.0f}a {game['stl']:.0f}s {game['blk']:.0f}b {game['tpm']:.0f}x3 "
        f"{game['to']:.0f}to {fg}fg"
    )


def availability(row: dict) -> str:
    if row.get("pool_status") == "WAIVERS":
        clear = row.get("waiver_clear")
        if clear:
            when = parse_iso(clear).strftime("%m/%d %H:%M UTC")
            return f"WA (clears {when}{' est.' if row.get('waiver_clear_estimated') else ''})"
        return "WA"
    return "FA"


def value_text(row: dict, punt: list[str]) -> str:
    """'+0.45 (league +0.30), rank #12' for a player row."""
    text = signed(row.get("value"), 2)
    if punt:
        text += f" (league {signed(row.get('league_value'), 2)})"
    if row.get("rank"):
        text += f", rank #{row['rank']}"
    return text


def cat_values_text(values: dict[str, float], punt: list[str]) -> str:
    return " | ".join(
        f"{cat} {signed(v, 2)}{' (punted)' if cat in punt else ''}" for cat, v in values.items()
    )


def advanced_lines(adv: dict | None, short: bool = False) -> list[str]:
    if not adv:
        return []
    shooting = (
        f"TS% {pct(adv['ts_pct'])} | eFG% {pct(adv['efg_pct'])} | 3P% {pct(adv['tp_pct'])} on "
        f"{num(adv['tpa'])} 3PA"
    )
    cons = adv.get("consistency")
    consistency = (
        f"Game-to-game value (last {cons['games']}): average {signed(cons['mean'], 2)}, "
        f"spread {cons['sd']:.2f}, floor {signed(cons['floor'], 2)}, "
        f"ceiling {signed(cons['ceiling'], 2)}, bad games {cons['bad_games'] * 100:.0f}%"
        if cons
        else None
    )
    per36 = adv.get("per36")
    per36_text = (
        "Per 36: " + ", ".join(f"{v} {k.upper().replace('TPM', '3PM')}" for k, v in per36.items())
        if per36
        else None
    )
    if short:
        return [
            x for x in (f"Advanced: {shooting} | AST/TO {num(adv['ast_to'], 2)}", consistency) if x
        ]
    played = (
        f" | played {adv['games_played']} of {adv['team_games']} team games"
        if adv.get("team_games")
        else ""
    )
    lines = [
        f"Advanced ({adv['source']}): {shooting} | FTA/FGA {num(adv['ft_rate'], 2)} | AST/TO "
        f"{num(adv['ast_to'], 2)} | OREB {num(adv['oreb'])} / DREB {num(adv['dreb'])} | stocks "
        f"{num(adv['stocks'])} | double-doubles "
        + (f"{adv['dd_rate'] * 100:.0f}%" if adv["dd_rate"] is not None else "-")
        + f" of recent games{played}",
        per36_text,
        consistency,
    ]
    return [x for x in lines if x]


def health_text(row: dict) -> str:
    text = row["health"]
    if row.get("expected_return") and row["injury_status"] not in ("ACTIVE", "NORMAL"):
        text += f", back ~{row['expected_return']}"
    return text


class Report:
    def __init__(self, view: dict, compact: bool) -> None:
        self.view = view
        self.meta = view["meta"]
        self.compact = compact
        self.lines: list[str] = []

    def add(self, *lines: str) -> None:
        self.lines.extend(lines)

    def section(self, title: str) -> None:
        self.add("", f"## {title}", "")

    def render(self) -> str:
        self.header()
        self.todo()
        self.rules()
        self.lineup()
        self.my_roster()
        self.alerts()
        self.pickups()
        self.matchup()
        self.game_counts()
        self.week_grid()
        self.recap()
        self.strategy()
        self.transactions()
        self.free_agents()
        self.hot_free_agents()
        self.simulator()
        self.stream_plan()
        self.opponent_changes()
        self.schedule()
        self.next_matchup()
        self.next_setup()
        self.acquisitions()
        self.waiver_order()
        self.important_changes()
        self.strength()
        self.season_totals()
        self.season_outlook()
        self.habits()
        self.punt_analysis()
        self.trade_targets()
        self.trade_ideas()
        if not self.compact:
            self.rankings()
            self.all_rosters()
            self.week_changes()
        self.popular()
        self.accuracy()
        self.notes()
        return "\n".join(self.lines).strip() + "\n"

    def game_counts(self) -> None:
        rows = self.view.get("game_counts") or []
        if not rows:
            return
        self.section("GAMES THIS MATCHUP")
        self.add(
            "Played = games so far (box scores of the current roster, max one per starting "
            "slot a day). Left = remaining games that fit a starting slot; Expected = those "
            "weighted by the chance the player plays (DTD 70% today and tomorrow, 85% after; "
            "Questionable 50%; Doubtful 20%; OUT 0 until the expected return). Streams = games "
            "other teams are expected to add with pickups (acquisitions left and their usual "
            "pace; none for me). Total = Played + Expected + Streams - games an opponent's lineup "
            "habits usually leave on the bench. OUT = games lost to OUT "
            "players; No slot = games with no free slot.",
            "",
        )
        self.lines.extend(
            table(
                [
                    "Team",
                    "Opponent",
                    "Played",
                    "Left",
                    "Expected",
                    "Streams",
                    "Total",
                    "Edge",
                    "OUT",
                    "Uncertain",
                    "No slot",
                ],
                (
                    [
                        r["team"] + (" (me)" if r.get("is_me") else ""),
                        r.get("opponent", "-"),
                        r["played"],
                        r["usable_remaining"],
                        f"{r['expected_remaining']:.1f}",
                        f"+{r['stream_games']:.1f}" if r["stream_games"] else "-",
                        f"{r['expected_total']:.1f}",
                        signed(r.get("edge")),
                        r["out_games"],
                        r["uncertain_games"],
                        r["no_slot_games"],
                    ]
                    for r in rows
                ),
            )
        )
        for r in rows[:2]:
            if r["injuries"]:
                self.add(
                    "",
                    f"Injuries behind the gap, {r['team']}: "
                    + "; ".join(
                        f"{i['name']} {i['status']} ({i['games']} games, "
                        f"-{num(i['lost'])} expected)"
                        for i in r["injuries"]
                    ),
                )

    def week_grid(self) -> None:
        grid = self.view.get("week_grid")
        if not grid or not grid["days"]:
            return
        code = {
            "start": "S",
            "doubt": "S?",
            "rest": "S~",
            "bench": "B",
            "out": "O",
            "played": "P",
            "missed": "x",
        }
        self.section("MY WEEK BY DAY")
        self.add(
            "Each game as opponent + code: S starts, S? starts but doubtful, S~ a star on the "
            "second night of a back-to-back (may rest), B no free slot, O out, P played, x did "
            "not play. @ = away.",
            "",
        )
        days = grid["days"]
        self.lines.extend(
            table(
                ["Player", "G", "Starts"] + [d["label"] for d in days],
                (
                    [p["name"] + (" (IR)" if p["ir"] else ""), p["games"], p["starts"]]
                    + [
                        f"{c['vs']} {code[c['kind']]}"
                        if (c := p["cells"].get(str(d["sp"])))
                        else "-"
                        for d in days
                    ]
                    for p in grid["players"]
                ),
            )
        )
        self.add(
            "",
            "My open slots: "
            + ", ".join(
                f"{d['label']} {d['open_slots']}" for d in days if d["open_slots"] is not None
            ),
            "NBA games: " + ", ".join(f"{d['label']} {d['nba_games']}" for d in days),
        )
        ideas = [d for d in days if d.get("ideas")]
        if ideas:
            self.add("", "Pickup ideas by open-slot day (expected categories added, best drop):")
            for d in ideas:
                self.add(
                    f"- {d['label']}: "
                    + "; ".join(
                        f"{i['name']} ({i['team']}) +{i['gain']:.2f}, drop {i['drop']}, "
                        f"{i['games_from_day']} games from that day"
                        for i in d["ideas"]
                    )
                )

    def header(self) -> None:
        m = self.meta
        self.add("# DAILY FANTASY REPORT", "")
        if m["demo"]:
            self.add("**DEMO DATA: invented league, not real players or stats.**", "")
        dates = m["matchup_dates"]
        span = ""
        if dates[0] and dates[1]:
            span = f" ({_label(dates[0])} - {_label(dates[1])})"
        self.add(
            f"Date: {m['date']}",
            f"League: {m['league']} (ESPN, {m['teams']}-team H2H categories, "
            f"season {m['season_label']})",
            f"My Team: {m['my_team'] or 'not found (set FANTASY_TEAM)'}",
            f"Data fetched: {m['fetched_at']} {m['timezone']} | ESPN scoring period "
            f"{m['scoring_period']} | Matchup {m['matchup_period']}{span}",
        )
        if m["compared_with"]:
            week = f"; 7-day view vs {m['week_ago']}" if m["week_ago"] else ""
            self.add(f"Compared with: snapshot of {m['compared_with']}{week}")
        else:
            self.add("Compared with: no earlier snapshot yet (changes start with the next day)")

    def rules(self) -> None:
        m = self.meta
        rules = m["rules"]
        cats = ", ".join(f"{c} (lower is better)" if c == "TO" else c for c in m["categories"])
        self.section("LEAGUE RULES")
        self.add(
            f"Categories: {cats}",
            f"Lineup: {rules['lineup']}",
            f"Max {rules['c_limit']} C-eligible players on the roster "
            f"(you have {self.view['my_c_count']})",
            f"Waivers: {rules['waiver_days']} day | Max {rules['acquisition_limit']} acquisitions "
            "per matchup | Daily lineup changes",
        )
        if m["punt"]:
            self.add(
                f"Strategy: punting {', '.join(m['punt'])}. Player values and rankings leave "
                f"{'it' if len(m['punt']) == 1 else 'them'} out; the matchup section still "
                "covers every category."
            )

    def lineup(self) -> None:
        self.section("TODAY'S LINEUP CHECK")
        check = self.view.get("lineup")
        if not check:
            self.add("No games left to set a lineup for.")
            return
        when = f"{check['day']} ({'today' if check['is_today'] else 'next game day'})"
        lock = f", first tip-off for my starters {check['lock'][11:]}" if check["lock"] else ""
        if check["lost_games"]:
            status = (
                f"{check['current_starts']} of {check['best_starts']} possible starts set: "
                f"{check['lost_games']} game(s) lost unless the lineup changes."
            )
        else:
            status = f"all {check['best_starts']} possible starts are set."
        self.add(f"{when}{lock}: {status}")
        for swap in check["swaps"]:
            tip = f", {swap['tipoff']}" if swap["tipoff"] else ""
            if swap["for"]:
                self.add(
                    f"- Start {swap['start']}{tip} in {swap['slot']} for {swap['for']} "
                    f"({swap['reason']})"
                )
            else:
                self.add(f"- Start {swap['start']}{tip} (rearrange slots to fit him)")
        for item in check["bench"]:
            self.add(f"- Bench {item['name']} ({item['reason']})")
        self.add(*(f"- Check before lock: {w}" for w in check["watch"]))
        self.add(*(f"- {flag}" for flag in check["ir"]))
        self.add(*(f"- Consider: {c}" for c in check["consider"]))
        self.add(f"Open starting slots that day: {check['open_slots']} (room to stream).")

    def my_roster(self) -> None:
        self.section("MY ROSTER")
        team = self.view["my_team"]
        if not team:
            self.add("My team was not found in the league (check FANTASY_TEAM).")
            return
        self.add(
            f"{team['name']} | record {team['record']} | waiver #{team['waiver_rank'] or '-'}",
            "Stats are season per-game averages (* = ESPN projection, no games yet). "
            "Games left / Usable are for this matchup.",
            "",
        )
        rows = []
        for r in team["roster"]:
            line, mark = stats_source(r)
            rows.append(
                [
                    r["name"] + mark,
                    r["pro_team"],
                    r["positions"],
                    r["slot"] or "-",
                    health_text(r),
                    r["gp"],
                    num(line["min"] if line else None),
                    minutes_list(r["last5_min"]),
                    *stat_cells(line),
                    r["games_remaining"],
                    r["usable_remaining"] if r["usable_remaining"] is not None else "-",
                    signed(r["value"], 2),
                    r["rank"] or "-",
                ]
            )
        self.add(
            *table(
                [
                    "Player",
                    "Team",
                    "Pos",
                    "Slot",
                    "Health",
                    "GP",
                    "MIN",
                    "Last5 MIN",
                    "FG%",
                    "FT%",
                    *(label for label, _ in STAT_COLUMNS),
                    "Games left",
                    "Usable",
                    "Value",
                    "Rank",
                ],
                rows,
            )
        )
        self.add("", "### Player details")
        for r in team["roster"]:
            self.player_details(r)

    def player_details(self, r: dict) -> None:
        self.add(
            "",
            f"**{r['name']}** ({r['pro_team']}, {r['positions'] or '?'}) | slot {r['slot'] or '-'}"
            f" | {health_text(r)}",
        )
        if r.get("injury_note"):
            self.add(f"- Injury: {r['injury_note']}")
        own = (
            f"{num(r['roster_pct'])}% ({signed(r['roster_pct_change'])})"
            if r["roster_pct"] is not None
            else "n/a"
        )
        self.add(
            f"- Eligible: {r['eligible'] or '-'} | Roster {own} | ESPN rater: "
            f"{rater_text(r['rater'])} | Draft rank {r['draft_rank'] or '-'}",
            f"- Season: {line_text(r['season'])}",
            f"- Last 7 days: {line_text(r['last7'])}",
            f"- Last 15 days: {line_text(r['last15'])}",
        )
        if not r["season"] and r["projected"]:
            self.add(f"- ESPN projection: {line_text(r['projected'], with_gp=False)}")
        punt = self.meta["punt"]
        self.add(
            f"- Value: {value_text(r, punt)} | per category: "
            f"{cat_values_text(r['cat_values'], punt)}"
        )
        for line in advanced_lines(r.get("advanced")):
            self.add(f"- {line}")
        if r["last5_games"]:
            self.add("- Last 5 games: " + "; ".join(game_text(g) for g in r["last5_games"]))
        usage = f"usage proxy {num(r['usage_proxy'])}"
        if r["usage_proxy_last5"] is not None:
            usage += f" (last 5: {num(r['usage_proxy_last5'])})"
        self.add(
            f"- Minutes last 5: {minutes_list(r['last5_min'])} | Starts last 5: "
            f"{r['last5_starts']}/{len(r['last5_min'])} | {usage}",
            f"- Role: {r['role']} | Trend: {r['trend']}"
            + (
                f" ({signed(r['min_delta'])} MIN vs {r['baseline_label']})"
                if r["min_delta"] is not None
                else ""
            ),
            f"- Matchup: {r['games_matchup']} games, {r['games_remaining']} left "
            f"({', '.join(r['game_days']) or 'none'}), usable {r['usable_remaining'] or 0}, "
            f"back-to-backs this matchup {r['b2b']}",
        )

    def alerts(self) -> None:
        self.section("INJURY / ROLE CHANGES")
        alerts = self.view["alerts"]
        if not alerts:
            self.add("No role or injury changes detected.")
            return
        for alert in alerts:
            self.add(
                f"**{alert['name']}** ({alert['pro_team']}) | {alert['owner']} | {alert['trend']}"
            )
            self.add(*(f"- {line}" for line in alert["lines"]), "")

    def matchup(self) -> None:
        self.section("CURRENT MATCHUP")
        mu = self.view["matchup"]
        if not mu:
            self.add("No current matchup found (off week, or my team not found).")
            return
        score = mu["score_now"]
        self.add(
            f"{mu['me']['name']} vs {mu['opp']['name']}",
            f"Opponent: {mu['opp']['name']}",
            f"Matchup {mu['period']}: {mu['dates'][0]} - {mu['dates'][1]}",
            f"Current score: {score['wins']}-{score['losses']}-{score['ties']} (W-L-T)",
            "",
            "Current:",
        )

        def value(cat: str, v: Any) -> str:
            return pct(v) if cat.endswith("%") else num(v, 0)

        leader = {"me": "me", "opp": "opp", "tie": "tie", None: "-"}
        self.add(
            *table(
                ["Cat", "Me", "Opp", "Leader"],
                (
                    [
                        c["cat"],
                        value(c["cat"], c["me"]),
                        value(c["cat"], c["opp"]),
                        leader[c["leader"]],
                    ]
                    for c in mu["current"]
                ),
            )
        )
        self.add("", "Projected final:")
        self.add(
            *table(
                ["Cat", "Me", "Opp", "Win %", "Call"],
                (
                    [
                        p["cat"],
                        value(p["cat"], p["me"]),
                        value(p["cat"], p["opp"]),
                        f"{p['p_win'] * 100:.0f}%",
                        p["call"],
                    ]
                    for p in mu["projected"]
                ),
            )
        )
        games = mu["games"]
        self.add(
            "",
            f"Likely win: {', '.join(mu['likely_wins']) or 'none'}",
            f"Likely loss: {', '.join(mu['likely_losses']) or 'none'}",
            f"Swing: {', '.join(mu['swing']) or 'none'}",
            f"Projected result: {mu['projected_record']} (W-L-T)",
            f"Games left: me {games['me']['scheduled_remaining']} scheduled / "
            f"{games['me']['usable_remaining']} usable / "
            f"{games['me']['expected_remaining']:.1f} expected; opponent "
            f"{games['opp']['scheduled_remaining']} / {games['opp']['usable_remaining']} / "
            f"{games['opp']['expected_remaining']:.1f}",
        )
        if mu.get("by_day"):
            self.add("", "Day by day so far (my lineup's total - opponent's, W = I won the day):")
            for d in mu["by_day"]:
                parts = []
                for cat, c in d["cats"].items():
                    fmt = (lambda v: f"{v:.3f}") if cat.endswith("%") else (lambda v: f"{v:.0f}")
                    mark = {"me": "W", "opp": "L", "tie": "T"}.get(c["leader"], "-")
                    me = fmt(c["me"]) if c["me"] is not None else "-"
                    opp = fmt(c["opp"]) if c["opp"] is not None else "-"
                    parts.append(f"{cat} {me}-{opp} {mark}")
                self.add(
                    f"- {d['label']} (games {d['games']['me']}-{d['games']['opp']}, day "
                    f"{d['won']}-{d['lost']}): " + ", ".join(parts)
                )
        trend = self.view.get("trend")
        if trend and len(trend["points"]) > 1:
            shown = trend["points"][-8:]
            self.add(
                "Win chance through the week: "
                + " -> ".join(f"{p['label']} {p['p'] * 100:.0f}%" for p in shown)
            )
            if trend["moves"]:
                self.add(
                    "My moves this matchup: "
                    + "; ".join(
                        f"{short_time(m['at'], self.meta['timezone'])} {m['text']}"
                        for m in trend["moves"]
                    )
                )
        outlook = mu["outlook"]
        at_least = {int(k): v for k, v in outlook["p_at_least"].items()}
        n = outlook["categories"]
        half = n // 2 + 1
        self.add(
            "",
            f"Win chances: expected categories won {outlook['expected_wins']:.1f} of {n}; chance "
            f"to win the matchup (more categories than the opponent): "
            f"{outlook['p_win_matchup'] * 100:.0f}%",
            "Category wins: "
            + ", ".join(
                f"at least {k}: {at_least[k] * 100:.0f}%"
                for k in range(max(0, half - 1), min(n, half + 2) + 1)
            ),
        )
        if mu["targets"]:
            punt = self.meta["punt"]
            self.add("", "What it takes (categories short of a likely win):", "")
            rows = []
            for t in mu["targets"]:
                pct_cat = t["cat"].endswith("%")
                fmt = (lambda v: f"{v:.3f}") if pct_cat else (lambda v: f"{v:.1f}")
                unit = " fewer" if t["cat"] == "TO" else ""
                likely = fmt(t["to_likely"]) + unit
                per_game = f"{t['per_game']:.2f}"
                if pct_cat and t["makes_to_likely"] is not None:
                    likely += f" (~{t['makes_to_likely']:.0f} more makes)"
                    per_game += " makes"
                rows.append(
                    [
                        t["cat"] + (" (punted)" if t["cat"] in punt else ""),
                        f"{t['p_win'] * 100:.0f}%",
                        signed(t["edge"], 3 if pct_cat else 1),
                        fmt(t["to_even"]) + (unit if t["to_even"] else ""),
                        likely,
                        per_game,
                    ]
                )
            self.add(
                *table(
                    ["Cat", "Win %", "Projected edge", "To draw even", "To 70%", "Per game left"],
                    rows,
                )
            )
        if mu["attempts_estimated"]:
            self.add(
                "(Current FGA/FTA are not in ESPN's matchup data; they are estimated from "
                "the lineups played so far to project FG% and FT%.)"
            )

    def strategy(self) -> None:
        self.section("CATEGORY STRATEGY THIS MATCHUP")
        st = self.view.get("strategy")
        if not st:
            self.add("No current matchup.")
            return
        groups = [
            ("Chase (biggest gain per extra game first)", st["chase"]),
            ("Protect", st["protect"]),
            ("Locked", st["locked"]),
            ("Concede", st["concede"]),
            ("Hold (streaming hurts it; win it with the lineup)", st["hold"]),
            ("Punted", st["punted"]),
        ]
        self.add(*(f"{label}: {', '.join(cats)}" for label, cats in groups if cats), "")
        self.add(
            *table(
                ["Cat", "Win %", "Plan", "Win % per extra streamer game"],
                (
                    [
                        r["cat"],
                        f"{r['p_win'] * 100:.0f}%",
                        r["plan"],
                        f"{r['leverage'] * 100:+.1f} pts",
                    ]
                    for r in st["categories"]
                ),
            )
        )
        if st["best_fits"]:
            fits = ", ".join(
                f"{f['name']} ({f['pro_team']}{': ' + ', '.join(f['helps']) if f['helps'] else ''})"
                for f in st["best_fits"]
            )
            self.add("", f"Free agents who fit the chase categories best: {fits}")

    def next_setup(self) -> None:
        self.section("NEXT WEEK SETUP")
        setup = self.view.get("next_setup")
        if not setup:
            self.add("No next matchup in the schedule.")
            return
        base, final = setup["base"], setup["final"]
        if not setup["steps"]:
            reason = (
                "no acquisitions left this week after the streaming plan's"
                if not setup["acquisitions_left"]
                else "no swap of my weakest players helps over the two weeks"
            )
            self.add(f"Nothing to pick up now for matchup {setup['period']}: {reason}.")
            return
        self.add(
            f"Pickups made before this week ends cost this week's acquisitions "
            f"({setup['acquisitions_left']} left after the streaming plan's "
            f"{setup['planned_first']}, gone on Monday) and play next week vs "
            f"{setup['opponent']} ({setup['dates'][0]} - {setup['dates'][1]}): expected "
            f"categories {base['expected_wins']:.1f} -> {final['expected_wins']:.1f}, win chance "
            f"{base['p_win_matchup'] * 100:.0f}% -> {final['p_win_matchup'] * 100:.0f}%, usable "
            f"games {setup['usable_before']} -> {setup['usable_after']}. Only the weakest "
            f"players are dropped ({', '.join(setup['droppable'])}).",
            "",
        )
        self.add(
            *table(
                ["Add", "Games", "Drop", "Games", "Next week", "Helps", "This week"],
                (
                    [
                        f"{s['add']} ({s['add_team']})" + (" [waivers]" if s["waiver"] else ""),
                        s["add_games"],
                        s["drop"],
                        s["drop_games"],
                        f"{signed(s['gain'], 2)} cats",
                        ", ".join(s["helps"]) or "-",
                        f"{signed(s['this_week']['categories_change'], 2)} cats"
                        if s["this_week"]
                        else "-",
                    ]
                    for s in setup["steps"]
                ),
            )
        )

    def next_matchup(self) -> None:
        self.section("NEXT MATCHUP PREVIEW")
        nm = self.view.get("next_matchup")
        if not nm:
            self.add("No next matchup in the schedule.")
            return
        games = nm["games"]
        outlook = nm["outlook"]
        self.add(
            f"Matchup {nm['period']} ({nm['dates'][0]} - {nm['dates'][1]}) vs {nm['opponent']} "
            f"(record {nm['opponent_record']})",
            f"With both rosters as they stand: expected categories {outlook['expected_wins']:.1f} "
            f"of {outlook['categories']}, win chance {outlook['p_win_matchup'] * 100:.0f}%",
            f"Games: me {games['me']['scheduled']} scheduled / {games['me']['usable']} usable; "
            f"opponent {games['opp']['scheduled']} / {games['opp']['usable']}",
            "",
        )
        self.add(
            *table(
                ["Cat", "My proj", "Opp proj", "Win %", "Call", "My strength rank", "Opp rank"],
                (
                    [
                        p["cat"],
                        pct(p["me"]) if p["cat"].endswith("%") else num(p["me"], 0),
                        pct(p["opp"]) if p["cat"].endswith("%") else num(p["opp"], 0),
                        f"{p['p_win'] * 100:.0f}%",
                        p["call"],
                        nm["ranks"].get(p["cat"], {}).get("me") or "-",
                        nm["ranks"].get(p["cat"], {}).get("opp") or "-",
                    ]
                    for p in nm["projected"]
                ),
            )
        )
        self.add("", "Days (streaming room is open slots on low-volume days):", "")
        self.add(
            *table(
                ["Day", "NBA games", "Volume", "My players", "My open slots", "Opp playing"],
                (
                    [
                        d["label"],
                        d["nba_games"],
                        d["volume"],
                        len(d["my_playing"]),
                        d["my_open_slots"],
                        d["opp_playing"],
                    ]
                    for d in nm["days"]
                ),
            )
        )

    def recap(self) -> None:
        r = self.view.get("recap")
        if not r:
            return
        self.section("LAST MATCHUP RECAP")
        score = f"{r['score']['wins']}-{r['score']['losses']}-{r['score']['ties']}"
        self.add(
            f"Matchup {r['period']} ({r['dates'][0]} - {r['dates'][1]}) vs {r['opponent']}: "
            f"{r['result']} {score}."
        )
        facts = []
        if r["games"]["me"] is not None:
            facts.append(f"games played {r['games']['me']} vs {r['games']['opp']}")
        if r["bench_games"]["me"] is not None:
            facts.append(f"left on bench {r['bench_games']['me']} vs {r['bench_games']['opp']}")
        if r["acquisitions"]["used"] is not None:
            facts.append(
                f"acquisitions used {r['acquisitions']['used']}/{r['acquisitions']['limit']}"
            )
        forecast = r.get("forecast")
        if forecast and forecast["p_win_matchup"] is not None:
            facts.append(
                f"first forecast {forecast['p_win_matchup'] * 100:.0f}% to win, "
                f"{forecast['called']}/{forecast['judged']} category calls right"
            )
        if facts:
            self.add("; ".join(facts) + ".")
        rows = []
        for c in r["categories"]:
            pct_cat = c["cat"].endswith("%")
            fmt = (lambda v: f"{v:.3f}") if pct_cat else (lambda v: f"{v:.0f}")
            margin = f"{c['margin'] * 100:+.1f} pts" if pct_cat else f"{c['margin']:+.0f}"
            rows.append(
                [
                    c["cat"],
                    fmt(c["me"]),
                    fmt(c["opp"]),
                    margin,
                    c["result"] + (" (close)" if c["close"] else ""),
                ]
            )
        self.add("")
        self.lines.extend(table(["Cat", "Me", "Opp", "Margin", "Result"], rows))
        if r["notes"]:
            self.add("", *(f"- {n}" for n in r["notes"]))

    def todo(self) -> None:
        actions = self.view.get("actions")
        if not actions:
            return
        self.section("TO DO NOW")
        when = actions["day"] or "-"
        lock = f", first tip-off {actions['lock']}" if actions["lock"] else ""
        status = "set" if actions["lineup_ok"] else "needs changes"
        line = f"Lineup for {when}{lock}: {status}."
        if actions["win_chance"] is not None:
            line += (
                f" Matchup win chance {actions['win_chance'] * 100:.0f}%, projected "
                f"{actions['projected_record']}."
            )
        self.add(line, "")
        labels = {
            "lineup": "LINEUP",
            "check": "CHECK",
            "pickup": "PICKUP",
            "opponent": "OPPONENT",
            "focus": "FOCUS",
        }
        for item in actions["items"]:
            extra = []
            if item["why"]:
                extra.append(item["why"])
            if item["when"]:
                extra.append(item["when"])
            tail = f" ({'; '.join(extra)})" if extra else ""
            self.add(f"- [{labels.get(item['kind'], item['kind'].upper())}] {item['text']}{tail}")
        if not actions["items"]:
            self.add("- Nothing to do.")
        plan = actions.get("plan")
        if plan:
            self.add(
                "",
                f"The streaming plan of {plan['steps']} pickup(s) takes the win chance "
                f"{plan['before'] * 100:.0f}% -> {plan['after'] * 100:.0f}%.",
            )

    def pickups(self) -> None:
        self.section("WHAT OTHER TEAMS PICKED UP (LAST 7 DAYS)")
        rows = self.view.get("pickups") or []
        if not rows:
            self.add("No adds or drops by other teams in the last 7 days.")
            return
        self.add(
            "Every add by another team, my opponent first. Stats are per game over the last "
            "15 days (season when there is nothing recent).",
        )
        for team in rows:
            acq = team["acquisitions"]
            label = "OPPONENT " if team["is_opp"] else ""
            self.add(
                "",
                f"{label}{team['team']} | acquisitions this matchup {acq['used']}/{acq['limit']}",
            )
            for a in team["adds"]:
                when = short_time(a["ts"], self.meta["timezone"]) if a["ts"] else "-"
                bits = [f"{a['positions'] or '?'}, {a['pro_team'] or '?'}", a["source"], when]
                line = a["recent"]
                if line:
                    fg = f"{line['fg_pct']:.3f}" if line["fg_pct"] is not None else "-"
                    ft = f"{line['ft_pct']:.3f}" if line["ft_pct"] is not None else "-"
                    bits.append(
                        f"{line['min']:.1f} MIN, {line['pts']:.1f} PTS, {line['tpm']:.1f} 3PM, "
                        f"{line['reb']:.1f} REB, {line['ast']:.1f} AST, {line['stl']:.1f} STL, "
                        f"{line['blk']:.1f} BLK, {line['to']:.1f} TO, FG% {fg}, FT% {ft}"
                    )
                if a["value"] is not None:
                    bits.append(f"value {signed(a['value'], 2)}")
                if a["roster_pct"] is not None:
                    bits.append(f"rostered {a['roster_pct']:.0f}%")
                if a["games_left"] is not None:
                    bits.append(f"{a['games_left']} games left this matchup")
                if a["health"] and a["health"] not in ("ACTIVE", "NORMAL"):
                    bits.append(a["health"])
                if not a["still_rostered"]:
                    bits.append("since dropped")
                self.add(f"- ADD {a['name']} ({' | '.join(bits)})")
            if team["drops"]:
                self.add(f"- DROP {', '.join(team['drops'])}")

    def hot_free_agents(self) -> None:
        rows = self.view.get("hot_free_agents")
        if not rows:
            return
        self.section("FREE AGENTS LIKELY TO GO SOON")
        self.add(
            "Momentum free agents (ESPN add trend, bigger role, injured teammate, teams in this "
            "league weak in his categories). Chance = how likely someone takes him soon.",
            "",
        )
        for r in rows:
            demand = f"{len(r['demand'])} teams need him" if r["demand"] else "no clear need"
            self.add(
                f"- {r['name']} ({r['positions']}, {r['pro_team']}) | chance {r['likelihood']} | "
                f"value {signed(r['value'], 2)} | good at {', '.join(r['strong']) or '-'} | "
                f"{demand} | {'; '.join(r['signals'])}"
            )

    def transactions(self) -> None:
        self.section("LEAGUE TRANSACTIONS SINCE LAST REPORT")
        rows = self.view["transactions"]
        if not rows:
            self.add("No transactions in the last 7 days.")
            return
        new = [r for r in rows if r["new"]]
        self.add(
            f"{len(new)} new since the last report; full last 7 days below ([NEW] = since last "
            "report).",
            "",
        )
        for r in rows:
            self.add("- " + self.transaction_text(r))

    def transaction_text(self, r: dict) -> str:
        actions = [f"ADD {n}" for n in r["adds"]] + [f"DROP {n}" for n in r["drops"]]
        actions += [f"TRADE {t}" for t in r["trades"]]
        extra = f" | {r['result']}" if r["result"] else ""
        extra += f" | bid ${r['bid']:.0f}" if r["bid"] else ""
        mark = "[NEW] " if r["new"] else ""
        when = short_time(r["ts"], self.meta["timezone"])
        moves = ", ".join(actions) or "-"
        return f"{mark}{when} | {r['team']} | {moves} | Source: {r['source']}{extra}"

    def free_agents(self) -> None:
        self.section("TOP FREE AGENTS")
        fas = self.view["free_agents"]
        if not fas:
            self.add("No free agents in the data.")
            return
        self.add(
            "Ranked by interest: value plus recent form, minutes trend, new starting role, injured "
            "teammates, return from injury, add rate and usable games for my roster.",
        )
        detailed = fas[:DETAILED_FREE_AGENTS]
        for i, r in enumerate(detailed, 1):
            line, mark = stats_source(r)
            label = "Projection" if mark else "Season"
            self.add(
                "",
                f"{i}. **{r['name']}**",
                f"   Team: {r['pro_team']} | Position: {r['positions'] or '?'} ({r['eligible']}) | "
                f"Status: {availability(r)}",
                f"   Health: {health_text(r)} | Roster: {num(r['roster_pct'])}% "
                f"({signed(r['roster_pct_change'])})",
                f"   Projected minutes: {num(r['projected_min'])}"
                + (
                    f" (ESPN preseason projection {num(r['espn_projected_min'])})"
                    if r["espn_projected_min"] is not None
                    and abs(r["espn_projected_min"] - r["projected_min"]) >= 4
                    else ""
                ),
                f"   {label}: {line_text(line, with_gp=not mark)}",
                f"   Last 5: {line_text(r['last5'], with_gp=False)}",
                f"   Last 5 MIN: {minutes_list(r['last5_min'])} | Starts last 5: "
                f"{r['last5_starts']}/{len(r['last5_min'])}",
                f"   Current role: {r['role']} | Role trend: {r['trend']}"
                + (f" ({signed(r['min_delta'])} MIN)" if r["min_delta"] is not None else ""),
                f"   Usable games this matchup: {r['usable_remaining']} of {r['games_remaining']}"
                + (f" ({', '.join(r['usable_days'])})" if r["usable_days"] else ""),
                f"   Value: {value_text(r, self.meta['punt'])}",
                *(f"   {line}" for line in advanced_lines(r.get("advanced"), short=True)),
                f"   Why: {'; '.join(r['reasons']) or 'value'}",
            )
        rest = fas[DETAILED_FREE_AGENTS:]
        if rest and not self.compact:
            self.add("", f"More free agents ({DETAILED_FREE_AGENTS + 1}-{len(fas)}):", "")
            rows = []
            for i, r in enumerate(rest, DETAILED_FREE_AGENTS + 1):
                line, mark = stats_source(r)
                rows.append(
                    [
                        i,
                        r["name"] + mark,
                        r["pro_team"],
                        r["positions"],
                        availability(r),
                        r["health"],
                        num(r["roster_pct"]),
                        signed(r["roster_pct_change"]),
                        num(line["min"] if line else None),
                        minutes_list(r["last5_min"]),
                        r["trend"],
                        *stat_cells(line),
                        signed(r["value"], 2),
                        r["usable_remaining"],
                        "; ".join(r["reasons"][:2]),
                    ]
                )
            self.add(
                *table(
                    [
                        "#",
                        "Player",
                        "Team",
                        "Pos",
                        "Status",
                        "Health",
                        "Ros%",
                        "+/-",
                        "MIN",
                        "Last5 MIN",
                        "Trend",
                        "FG%",
                        "FT%",
                        *(label for label, _ in STAT_COLUMNS),
                        "Value",
                        "Usable",
                        "Why",
                    ],
                    rows,
                )
            )
        streamers = self.view["streamers"]
        if streamers:
            self.add("", "### Streaming targets (games on days with an open starting slot)", "")
            self.add(
                *table(
                    [
                        "Player",
                        "Team",
                        "Pos",
                        "Health",
                        "Usable",
                        "Games left",
                        "Days",
                        "MIN",
                        "Value",
                    ],
                    (
                        [
                            r["name"],
                            r["pro_team"],
                            r["positions"],
                            r["health"],
                            r["usable_remaining"],
                            r["games_remaining"],
                            ", ".join(r["usable_days"]),
                            num(r["projected_min"]),
                            signed(r["value"], 2),
                        ]
                        for r in streamers
                    ),
                )
            )

    def simulator(self) -> None:
        self.section("ADD/DROP SIMULATOR")
        sim = self.view.get("moves")
        if not sim or not sim["moves"]:
            self.add("No current matchup to simulate.")
            return
        base = sim["base"]
        acq = sim["acquisitions_left"]
        self.add(
            f"Now: expected categories won {base['expected_wins']:.1f}, matchup win chance "
            f"{base['p_win_matchup'] * 100:.0f}%. Each row adds the free agent in place of the "
            f"weakest player it helps most to drop ({', '.join(sim['drop_candidates'])}), from the "
            "day he can play (waiver players once they clear), and re-projects the rest of the "
            f"matchup. Acquisitions left this matchup: {acq if acq is not None else '?'}.",
            "",
        )
        if acq == 0:
            self.add("No acquisitions left: these moves only count from the next matchup.", "")
        rows = []
        for m in sim["moves"]:
            changes = ", ".join(
                f"{c['cat']} {c['change'] * 100:+.0f}%" for c in m["category_changes"][:3]
            )
            rows.append(
                [
                    m["add"],
                    m["add_team"],
                    m["drop"],
                    m["waiver_until"] or "now",
                    f"{m['usable_change']:+d}",
                    signed(m["expected_wins_change"], 2),
                    f"{m['p_win_after'] * 100:.0f}% ({signed(m['p_win_change'] * 100, 0)})",
                    changes or "-",
                    signed(m["value_change"], 2),
                ]
            )
        self.add(
            *table(
                [
                    "Add",
                    "Team",
                    "Drop",
                    "Playable from",
                    "Usable games",
                    "Exp. cats",
                    "Matchup win %",
                    "Biggest category changes",
                    "Season value",
                ],
                rows,
            )
        )

    def stream_plan(self) -> None:
        self.section("STREAMING PLAN")
        plan = self.view.get("stream_plan")
        if not plan:
            self.add("No current matchup to plan for.")
            return
        base, final = plan["base"], plan["final"]
        if not plan["steps"]:
            reason = (
                "no acquisitions left"
                if not plan["acquisitions_left"]
                else "no pickup adds enough to be worth an acquisition"
            )
            self.add(f"No moves planned: {reason}.")
            return
        self.add(
            f"Using {len(plan['steps'])} of {plan['acquisitions_left']} acquisitions left: "
            f"expected categories {base['expected_wins']:.1f} -> {final['expected_wins']:.1f}, "
            f"matchup win chance {base['p_win_matchup'] * 100:.0f}% -> "
            f"{final['p_win_matchup'] * 100:.0f}%, "
            f"usable games {plan['usable_before']} -> {plan['usable_after']}. Only the weakest "
            f"players are dropped ({', '.join(plan['droppable'])}) or streamers the plan added. "
            "Re-check daily: injuries and new free agents change it.",
            "",
        )
        for i, step in enumerate(plan["steps"], 1):
            how = "claim on waivers" if step["waiver"] else "add"
            self.add(
                f"{i}. {step['day']}: {how} {step['add']} ({step['add_team']}), drop "
                f"{step['drop']}{' (streamer)' if step['drop_is_streamer'] else ''}: "
                f"{signed(step['gain'], 2)} expected categories, usable games "
                f"{step['usable_games_added']:+d}"
            )
        self.add("", "Category odds before -> after the plan:", "")
        self.add(
            *table(
                ["Cat", "Now", "With plan"],
                (
                    [c["cat"], f"{c['before'] * 100:.0f}%", f"{c['after'] * 100:.0f}%"]
                    for c in plan["categories"]
                ),
            )
        )

    def trade_ideas(self) -> None:
        ideas = self.view.get("trade_ideas")
        if ideas is None:
            return
        self.section("TRADE IDEAS (GOOD FOR BOTH SIDES)")
        if not ideas:
            self.add("No trade found that helps both teams right now.")
            return
        self.add(
            "Every 1-for-1 and 2-for-1 scored on each team's needs, then checked exactly: the "
            "categories I'd expect to win in a week against the rest of the league go up (punt "
            "left out) and the partner's don't go down. That counts how big a lead or a gap "
            "is, so a trade can give away a category I win easily and still be a gain.",
            "",
        )
        for t in ideas:
            give = ", ".join(p["name"] for p in t["give"])
            get = ", ".join(p["name"] for p in t["get"])
            matchup = ""
            if t["matchup"]:
                matchup = (
                    f" | this matchup {t['matchup']['p_win_before'] * 100:.0f}% -> "
                    f"{t['matchup']['p_win_after'] * 100:.0f}%"
                )
            self.add(
                f"- With {t['partner']}: give {give}, get {get} | my expected categories a "
                f"week {t['weekly_before']:.2f} -> {t['weekly_after']:.2f} | theirs "
                f"{t['partner_weekly_before']:.2f} -> {t['partner_weekly_after']:.2f} | "
                f"helps me in {', '.join(t['helps_me']) or '-'}; "
                f"them in {', '.join(t['helps_them']) or '-'}"
                f"{matchup}"
            )

    def trade_targets(self) -> None:
        self.section("TRADE TARGETS")
        tt = self.view.get("trade_targets")
        if not tt:
            self.add("My team wasn't found.")
            return

        def who(r: dict) -> str:
            return (
                f"{r['name']} ({r['pro_team']}, {r['positions']}, {r['owner']}): value "
                f"{signed(r['value'], 2)}, league value {signed(r['league_value'], 2)}"
            )

        punt = self.meta["punt"]
        if punt:
            self.add(f"Worth more to me than to the league (punting {', '.join(punt)}): buy")
            self.add(*(f"- {who(r)}" for r in tt["buy"]) if tt["buy"] else ["- none found"])
            self.add("", "Worth more to the league than to me: sell")
            self.add(*(f"- {who(r)}" for r in tt["sell"]) if tt["sell"] else ["- none found"])
            self.add("")
        if tt["needs"]:
            self.add(
                f"My weakest categories: {', '.join(tt['needs'])}. Players who add most there:"
            )
            self.add(*(f"- {who(r)}" for r in tt["need_targets"]))

    def season_outlook(self) -> None:
        so = self.view.get("season_outlook")
        if not so:
            return
        self.section("SEASON OUTLOOK")
        assumed = " (assumed)" if so["playoff_teams_assumed"] else ""
        self.add(
            f"Rest of the regular season ({so['matchups_left']} matchups incl. this one) "
            f"simulated on ESPN's schedule from current rosters. Top {so['playoff_teams']}"
            f"{assumed} make the playoffs; standings count {so['scoring']}. Playoff-week games "
            f"= NBA games of each roster's players in playoff weeks "
            f"{', '.join(map(str, so['playoff_weeks'])) or '-'}.",
            "",
        )
        self.lines.extend(
            table(
                ["Team", "Record", "Projected", "Playoff %", "Avg seed", "Playoff-week games"],
                (
                    [
                        r["team"] + (" (me)" if r["is_me"] else ""),
                        r["record"],
                        r["projected"],
                        f"{r['playoff_pct'] * 100:.0f}%",
                        f"{r['avg_seed']:.1f}",
                        r["playoff_games"] if r["playoff_games"] is not None else "-",
                    ]
                    for r in so["rows"]
                ),
            )
        )

    def punt_analysis(self) -> None:
        pa = self.view.get("punt_analysis")
        if not pa:
            return
        self.section("PUNT ANALYSIS")
        self.add(
            "My league place counting only the categories I'd still play for (average category "
            "rank), and the cost of conceding: categories per week I'd expect to win in what I "
            f"punt, vs the average team. Best fit now: {pa['best'] or '-'}.",
            "",
        )
        rows = sorted(pa["rows"], key=lambda r: (r["place"], r["cost"]))
        self.lines.extend(
            table(
                ["Punt", "Place", "Avg rank", "Cost/week", "Expected cats", "Top-3", "Bottom-3"],
                (
                    [
                        r["label"] + (" (current)" if r["current"] else ""),
                        f"#{r['place']}",
                        f"{r['avg_rank']:.2f}",
                        f"-{r['cost']:.2f}" if r["cost"] else "-",
                        f"{r['expected_cats']:.2f}",
                        ", ".join(r["strong"]) or "-",
                        ", ".join(r["weak"]) or "-",
                    ]
                    for r in rows
                ),
            )
        )

    def habits(self) -> None:
        rows = self.view.get("habits")
        if not rows:
            return
        self.section("MANAGER HABITS")
        self.add(
            "Lineups (last two weeks of daily lineups): games left on the bench while a starting "
            "slot was empty or idle (upper bound). Pickup pace = acquisitions per finished "
            "matchup (* = league pace or assumed).",
            "",
        )
        self.lines.extend(
            table(
                ["Team", "Days", "Bench games", "Per week", "Adds 7d", "Pace", "Acq left"],
                (
                    [
                        r["team"] + (" (me)" if r["is_me"] else " (opp)" if r["is_opp"] else ""),
                        r["days"],
                        r["lost_games"],
                        num(r["lost_per_week"]) if r["lost_per_week"] is not None else "-",
                        r["adds_7d"],
                        f"{r['weekly_rate']:.1f}" + ("" if r["rate_basis"] == "own pace" else "*"),
                        r["acquisitions_left"],
                    ]
                    for r in rows
                ),
            )
        )

    def season_totals(self) -> None:
        rows = self.view.get("season_standings")
        if not rows:
            return
        self.section("STANDINGS AND SEASON STATS (as on ESPN)")
        self.add(
            "Each category won in a matchup counts as a win. Seed = ESPN's current playoff "
            "seed. Totals are season to date; (n) = league rank, 1 best, TO low is best.",
            "",
        )
        cats = list(rows[0]["values"])

        def label(r: dict) -> str:
            return r["team"] + (" (me)" if r["is_me"] else " (opp)" if r["is_opp"] else "")

        self.add(
            *table(
                ["Seed", "Team", "Division", "W-L-T", "PCT", "GB"],
                (
                    [
                        r["seed"] or "-",
                        label(r),
                        r["division"] or "-",
                        r["record"],
                        f"{r['pct']:.3f}".lstrip("0"),
                        num(r["gb"]) if r["gb"] else "--",
                    ]
                    for r in rows
                ),
            )
        )
        self.add("")
        self.add(
            *table(
                ["Team", *cats, "Avg rank"],
                (
                    [label(r)]
                    + [
                        (pct(r["values"].get(c)) if c.endswith("%") else num(r["values"].get(c), 0))
                        + f" ({r['ranks'].get(c, '-')})"
                        for c in cats
                    ]
                    + [f"{r['avg_rank']:.1f}"]
                    for r in rows
                ),
            )
        )

    def opponent_changes(self) -> None:
        self.section("OPPONENT ROSTER CHANGES")
        mu = self.view["matchup"]
        opp = next((t for t in self.view["teams"] if t["is_opp"]), None)
        if not mu or not opp:
            self.add("No current opponent.")
            return
        moves = [m for m in self.view["changes"]["roster_moves"] if m["is_opp"]]
        injuries = [
            i for i in self.view["changes"]["injuries"] if i["owner"].startswith("OPPONENT")
        ]
        recent = [t for t in self.view["transactions"] if t["team_id"] == opp["id"]]
        if not (moves or injuries or recent):
            self.add(f"{opp['name']}: no roster moves or injury changes since the last report.")
        for move in moves:
            if move["added"]:
                self.add(f"- Added since last report: {', '.join(move['added'])}")
            if move["dropped"]:
                self.add(f"- Dropped since last report: {', '.join(move['dropped'])}")
        for item in injuries:
            self.add(f"- {item['name']} injury: {item['from']} -> {item['to']}")
        if recent:
            self.add("- Transactions in the last 7 days:")
            self.add(*(f"  - {self.transaction_text(t)}" for t in recent))
        acq = opp["acquisitions"]
        self.add(
            "",
            f"{opp['name']}: record {opp['record']} | acquisitions this matchup "
            f"{acq['used']}/{acq['limit']} | games left {opp['games_remaining']} "
            f"(usable {opp['usable_remaining']})",
            "",
        )
        self.roster_table(opp["roster"])

    def roster_table(self, roster: list[dict], slim: bool = False) -> None:
        """A fantasy roster; `slim` leaves the per-game stats to PLAYER RANKINGS."""
        rows = []
        for r in roster:
            line, mark = stats_source(r)
            stats = [] if slim else stat_cells(line)
            rows.append(
                [
                    r["name"] + mark,
                    r["pro_team"],
                    r["positions"],
                    r["slot"] or "-",
                    health_text(r),
                    signed(r["value"], 2),
                    r["rank"] or "-",
                    num(line["min"] if line else None),
                    minutes_list(r["last5_min"]),
                    r["trend"],
                    *stats,
                    num(r["roster_pct"]),
                    r["games_remaining"],
                ]
            )
        stat_headers = [] if slim else ["FG%", "FT%", *(label for label, _ in STAT_COLUMNS)]
        self.add(
            *table(
                [
                    "Player",
                    "Team",
                    "Pos",
                    "Slot",
                    "Health",
                    "Value",
                    "Rank",
                    "MIN",
                    "Last5 MIN",
                    "Trend",
                    *stat_headers,
                    "Ros%",
                    "Games left",
                ],
                rows,
            )
        )

    def schedule(self) -> None:
        self.section("SCHEDULE")
        sched = self.view["schedule"]
        mu = self.view["matchup"]
        my_team = self.view["my_team"]
        if my_team:
            self.add(
                f"My remaining games: {my_team['games_remaining']} scheduled, "
                f"{my_team['usable_remaining']} usable"
            )
        if mu:
            games = mu["games"]["opp"]
            self.add(
                f"Opponent remaining games: {games['scheduled_remaining']} scheduled, "
                f"{games['usable_remaining']} usable"
            )
        self.add(
            f"Low-volume NBA days (<=5 games): {', '.join(sched['low_volume_days']) or 'none'}",
            f"High-volume NBA days (>=10 games): {', '.join(sched['high_volume_days']) or 'none'}",
            "",
        )
        if sched["days"]:
            self.add(
                *table(
                    [
                        "Day",
                        "NBA games",
                        "Volume",
                        "My players playing",
                        "My open slots",
                        "Benched (no slot)",
                        "Out",
                        "Opp playing",
                        "Opp open slots",
                    ],
                    (
                        [
                            d["label"],
                            d["nba_games"],
                            d["volume"],
                            f"{len(d['my_playing'])}: {', '.join(d['my_playing']) or '-'}",
                            f"{d['my_open_slots']} ({', '.join(d['my_open_slot_names']) or '-'})",
                            ", ".join(d["my_benched"]) or "-",
                            ", ".join(d["my_out"]) or "-",
                            d["opp_playing"],
                            "-" if d["opp_open_slots"] is None else d["opp_open_slots"],
                        ]
                        for d in sched["days"]
                    ),
                )
            )
        else:
            self.add("No games left in this matchup.")
        if my_team:
            self.add("", "My players' remaining games:")
            for r in my_team["roster"]:
                if r["slot"] == "IR":
                    continue
                days = ", ".join(r["game_days"]) or "none"
                self.add(
                    f"- {r['name']}: {r['games_remaining']} left ({days}), usable "
                    f"{r['usable_remaining'] or 0}, back-to-backs this matchup {r['b2b']}"
                )

    def acquisitions(self) -> None:
        self.section("ACQUISITIONS")
        acq = self.view["acquisitions"]
        if not acq:
            self.add("Unknown (my team not found).")
            return
        self.add(
            "Used this matchup:",
            f"{acq['used']} / {acq['limit']}",
            "Remaining:",
            f"{acq['remaining']}",
        )
        if acq["season_total"] is not None:
            self.add(f"Season total acquisitions: {acq['season_total']}")
        if acq["counted_from_transactions"]:
            self.add("(Counted from this matchup's transactions; ESPN gave no matchup total.)")
        ir = self.view["my_ir"]
        if ir:
            self.add("", "IR status:")
            if ir["players"]:
                for p in ir["players"]:
                    back = f", expected back {p['expected_return']}" if p["expected_return"] else ""
                    self.add(f"- IR slot: {p['name']} ({p['health']}{back})")
            else:
                self.add(f"- IR slot empty ({ir['slots']} available)")
            self.add(*(f"- {flag}" for flag in ir["flags"]))

    def waiver_order(self) -> None:
        self.section("WAIVER ORDER")
        for item in self.view["waiver_order"]:
            mark = " (you)" if item["is_me"] else ""
            self.add(f"{item['rank'] or '-'}. {item['team']}{mark}")

    def important_changes(self) -> None:
        self.section("IMPORTANT CHANGES SINCE YESTERDAY")
        changes = self.view["changes"]
        if changes["since"] is None:
            self.add("First snapshot: nothing to compare with yet.")
            return
        bullets = changes["bullets"]
        if not bullets:
            self.add("No important changes since the last snapshot.")
        for bullet in bullets[:25]:
            self.add(f"- {bullet}")
        if len(bullets) > 25:
            self.add(f"- ... and {len(bullets) - 25} smaller changes")

    def strength(self) -> None:
        self.section("CATEGORY STRENGTH (projected, rank 1 = best)")
        cats = self.meta["categories"]
        self.add(
            "Per-game output of each roster's healthy, non-IR players from the projection line; "
            "TO ranked low-is-best.",
            "",
        )
        teams = sorted(
            self.view["teams"],
            key=lambda t: (
                sum(t["strength"]["ranks"].values()) / max(len(t["strength"]["ranks"]), 1)
            ),
        )
        rows = []
        for t in teams:
            ranks = t["strength"]["ranks"]
            avg = sum(ranks.values()) / len(ranks) if ranks else 0
            name = t["name"] + (" (me)" if t["is_me"] else " (opp)" if t["is_opp"] else "")
            rows.append([name, *(ranks.get(c, "-") for c in cats), f"{avg:.1f}"])
        self.add(*table(["Team", *cats, "Avg rank"], rows))
        self.add("", "Category values (per game):", "")
        value_rows = []
        for t in teams:
            values = t["strength"]["values"]
            value_rows.append(
                [t["name"]]
                + [pct(values.get(c)) if c.endswith("%") else num(values.get(c)) for c in cats]
            )
        self.add(*table(["Team", *cats], value_rows))
        if self.compact:
            return
        for t in teams:
            ranks = t["strength"]["ranks"]
            if not ranks:
                continue
            by_rank = sorted(ranks.items(), key=lambda kv: kv[1])
            self.add("", f"Team: {t['name']}")
            self.add(*(f"{cat} rank: {ranks[cat]}" for cat in cats if cat in ranks))
            self.add(
                f"Strongest: {', '.join(c for c, _ in by_rank[:3])} | Weakest: "
                f"{', '.join(c for c, _ in by_rank[-3:])}"
            )

    def rankings(self) -> None:
        rankings = self.view["rankings"]
        key = rankings["default"]
        label = next(r["label"] for r in rankings["ranges"] if r["key"] == key)
        self.section("PLAYER RANKINGS")
        rows = rankings["rows"][key]
        if not rows:
            self.add("No player stats to rank yet.")
            return
        punt = self.meta["punt"]
        teams = self.meta["teams"]
        cats = rankings["categories"]
        self.add(
            f"Range: {label} | top {RANKING_ROUNDS} rounds ({RANKING_ROUNDS * teams} players) by "
            + ("punt value" if punt else "value")
            + ". Values are per-game z-scores against the rostered players (about +1 for a "
            "first-rounder, 0 an average rostered player in this league)."
            + (
                f" Punting {', '.join(punt)}: Value leaves it out, LeagV counts it." if punt else ""
            ),
            "Owner: ME = my team, OPP = current opponent, team abbreviations: "
            + ", ".join(f"{t['abbrev']} = {t['name']}" for t in self.view["teams"] if t["abbrev"])
            + ". USG is the usage proxy, (FGA + 0.44 FTA + TO) per 36 minutes.",
            "",
        )
        value_heads = ["Value", "LeagV", "Punt+"] if punt else ["Value"]
        headers = [
            "Rnd",
            "Rank",
            *value_heads,
            "Name",
            "Team",
            "Pos",
            "Owner",
            "Inj",
            "G",
            "MIN",
            "PTS",
            "3PM",
            "REB",
            "AST",
            "STL",
            "BLK",
            "FG%",
            "FGA",
            "FT%",
            "FTA",
            "TO",
            "USG",
            *(VALUE_LABELS.get(c, c) for c in cats),
            "L15 Value",
        ]
        body = []
        for r in rows[: RANKING_ROUNDS * teams]:
            values = [signed(r["value"], 2)]
            if punt:
                values += [
                    signed(r["league_value"], 2),
                    signed(r["value"] - r["league_value"], 2),
                ]
            body.append(
                [
                    r["round"],
                    r["rank"],
                    *values,
                    r["name"],
                    r["pro_team"],
                    r["positions"],
                    r["owner_short"],
                    r["injury"] or "-",
                    r["gp"],
                    num(r["min"]),
                    num(r["pts"]),
                    num(r["tpm"]),
                    num(r["reb"]),
                    num(r["ast"]),
                    num(r["stl"]),
                    num(r["blk"]),
                    pct(r["fg_pct"]),
                    num(r["fga"]),
                    pct(r["ft_pct"]),
                    num(r["fta"]),
                    num(r["to"]),
                    num(r["usage_proxy"]),
                    *(signed(r["values"].get(c), 2) for c in cats),
                    signed(r.get("last15_value"), 2),
                ]
            )
        self.add(*table(headers, body))

    def all_rosters(self) -> None:
        self.section("ALL TEAM ROSTERS")
        for t in self.view["teams"]:
            if t["is_me"]:
                continue
            acq = t["acquisitions"]
            tag = " (current opponent)" if t["is_opp"] else ""
            self.add(
                f"### {t['name']}{tag}",
                f"Record {t['record']} | waiver #{t['waiver_rank'] or '-'} | acquisitions this "
                f"matchup {acq['used']}/{acq['limit']} | games left {t['games_remaining']} "
                f"(usable {t['usable_remaining']})",
                "",
            )
            self.roster_table(t["roster"], slim=True)
            self.add("")

    def week_changes(self) -> None:
        self.section("CHANGES VS 7 DAYS AGO")
        changes = self.view["changes_week"]
        if changes["since"] is None:
            self.add("No snapshot from 7 days ago yet.")
            return
        for bullet in changes["bullets"][:20]:
            self.add(f"- {bullet}")
        if not changes["bullets"]:
            self.add("No notable changes over the week.")

    def popular(self) -> None:
        self.section("MOST ROSTERED FREE AGENTS")
        rows = self.view["popular_free_agents"]
        if not rows:
            self.add("None.")
            return
        self.add(
            *table(
                ["Player", "Team", "Pos", "Health", "Ros%", "+/-"],
                (
                    [
                        r["name"],
                        r["pro_team"],
                        r["positions"],
                        r["health"],
                        num(r["roster_pct"]),
                        signed(r["roster_pct_change"]),
                    ]
                    for r in rows
                ),
            )
        )

    def accuracy(self) -> None:
        self.section("FORECAST ACCURACY")
        acc = self.view.get("accuracy")
        if not acc:
            self.add(
                "No finished matchup with recorded forecasts yet: the log starts filling after the "
                "first full week of daily refreshes."
            )
            return

        def brier(value: float | None) -> str:
            return f"{value:.3f}" if value is not None else "-"

        self.add(
            f"{acc['forecasts']} category forecasts over {acc['matchups']} finished matchup(s). "
            f"Brier score {brier(acc['brier'])} (0 perfect, 0.25 a coin flip); from each week's "
            f"first forecast {brier(acc['brier_first'])}; matchup winner "
            f"{brier(acc['brier_matchup'])}.",
        )
        if acc["likely_correct"] is not None:
            self.add(
                "Likely win / likely loss calls that came true: "
                f"{acc['likely_correct'] * 100:.0f}% of {acc['likely_calls']}."
            )
        if acc["calibration"]:
            self.add("")
            self.add(
                *table(
                    ["Forecast confidence", "Forecasts", "Expected", "Came true"],
                    (
                        [
                            c["range"],
                            c["forecasts"],
                            f"{c['expected'] * 100:.0f}%",
                            f"{c['actual'] * 100:.0f}%",
                        ]
                        for c in acc["calibration"]
                    ),
                )
            )

    def notes(self) -> None:
        self.section("DATA NOTES")
        self.add(
            "- Source: ESPN Fantasy API (league, rosters, free agents, transactions, game logs) "
            "and ESPN's NBA injury report.",
            '- "Last 15 days" is ESPN\'s own split; ESPN has no 14-day split.',
            "- Projection line: season averages blended with ESPN's projection (worth 10 games), "
            "then 35% weight on the last 15 days.",
            '- Usage %: ESPN doesn\'t publish it; "usage proxy" is (FGA + 0.44 FTA + TO) per 36 '
            "minutes.",
            "- Usable games: days a player gets a starting slot in the best possible lineup "
            "(positions respected, best players first); for free agents, days with an open slot "
            "he can fill on the current roster.",
            "- Win %: remaining output treated as random around the projection; 70%+ is a "
            "likely win, 30% or less a likely loss.",
            "- Role trend: last-5 minutes vs the 10 games before (or season average); 4+ MIN is "
            "UP/DOWN. Expected minutes from an injured teammate are an estimate.",
            "- Roster % and its change are across all ESPN leagues.",
            "- Value: average per-game z-score against the rostered players, percentages "
            "weighted by attempts and turnovers counted against; about +1 is a first-round "
            "player, 0 an average rostered player. Rank is by value in the PLAYER RANKINGS range; "
            "L15 Value uses the last 15 days.",
            "- Matchup win chance: categories treated as independent (they're not quite: a big "
            "night lifts several at once), so read it as a guide. Category wins are counted, so "
            "every expected category matters even when the matchup is decided.",
            "- What it takes: extra output needed over the remaining days to draw even and to "
            "reach a 70% chance, with the same per remaining usable game.",
            "- Add/drop simulator: the rest of the matchup re-projected with the pickup in place "
            "of the drop; season value is the difference in per-game value.",
            "- Streaming plan: greedy over the acquisitions left; each pickup starts on his "
            "first game day and the dropped player keeps his games until the day before.",
            "- Game-to-game value: each recent game scored like the rankings; spread is the "
            "standard deviation, floor and ceiling the 20th and 80th percentile, bad games "
            "below -0.5.",
        )
        for warning in self.meta["warnings"]:
            self.add(f"- Warning: {warning}")


def _label(iso_date: str) -> str:
    return day_label(date.fromisoformat(iso_date))


def render_report(view: dict, compact: bool = False) -> str:
    return Report(view, compact).render()
