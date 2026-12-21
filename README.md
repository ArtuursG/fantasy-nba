# fantasy-nba

A daily read of one ESPN head-to-head categories league: this week's
matchup odds, what to pick up and when, the lineup to set, and a report
to paste into ChatGPT. Personal project.

https://artuursg.github.io/fantasy-nba/

## Running it

```
uv run fantasy serve
```

opens the dashboard on this computer. It needs the league and, for a
private league, two ESPN cookies: copy `.dev.vars.example` to `.dev.vars`
and fill it in, or use the Setup tab. `--demo` runs it on an invented
league instead.

| Command | What it does |
|---|---|
| `fantasy serve` | The dashboard, on 127.0.0.1 |
| `fantasy refresh` | Read the league from ESPN and store a snapshot |
| `fantasy report` | The report from the latest snapshot (`--compact`, `--brief`) |
| `fantasy check --notify` | Refresh and send the to-do list to Telegram |
| `fantasy daily` | Refresh and write the report (what the hourly workflow runs) |
| `fantasy backtest` | Replay every stored snapshot and score the forecasts |
| `fantasy export` | The dashboard as static files (`--shell`, `--data`, `--history`) |

## Where things live

- `data/fantasy.db`: every snapshot (one a day once the day is over), the
  forecasts made and the results. Not in the repository.
- `.dev.vars`: league, cookies, Telegram token. Not in the repository.
- The hosted page: `.github/workflows/daily.yml` reads ESPN every hour and
  replaces the `data` branch (`data.json` for the page, `history.db` as a
  copy of the history without the members' ESPN account names);
  `pages.yml` deploys the page itself when its code changes.

## How the numbers are made

- A player's per-game line is his season average, pulled toward ESPN's
  projection while the sample is small and toward the last 15 days once
  there is more (`analysis/stats.py`).
- A matchup's remaining output is each day's best lineup times those
  lines; each category's chance comes from the projected margin and its
  spread (`analysis/matchup.py`).
- The streaming plan, next week's setup and the trade ideas all re-project
  the matchup with a changed roster and keep what adds expected categories
  (`analysis/planner.py`, `nextweek.py`, `trade.py`).
- `fantasy backtest` is the check on all of it: change a number in the
  model, run it, and see whether the forecasts of the weeks already played
  got better.

## Reading the Matchup tab

- **Streaming plan** compares two greedy paths when possible. The second
  starts with the runner-up pickup and searches the top 15 opening candidates.
  It checks the center limit after each move and reports gains in date order.
  Switch between expected categories and matchup win chance. Search thresholds
  are 0.03 categories and 0.5 percentage points respectively. Reports and
  reminders keep the categories plan.
- **Monte Carlo** compares the usual independent odds with 2,000 repeatable
  trials. Each projected start with at least three past games draws a whole
  box score centered on that player's history. Those deviations supply up to
  80% of margin variance, scaled by coverage. Independent noise fills the
  balance. Both estimates use the same projected margins and spreads.
- **Forecast accuracy** shows each finished week's first recorded win chance,
  outcome and category Brier score. Lower scores are better.

On a public deployment with a missing cache, the daily job checks the data
branch and validates its SQLite backup before replacing the local file.
A failed lookup, download or validation stops publication. Only a successful
lookup with no data branch permits a fresh start.

## Development

```
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
```
