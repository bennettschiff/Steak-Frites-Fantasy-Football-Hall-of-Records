import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { buildTradeHistory } from "../src/lib/trades.ts";

const season = (year) => JSON.parse(readFileSync(new URL(`../../data/seasons/${year}.json`, import.meta.url), "utf8"));

test("reconciles archived swaps with team counters and drops reciprocal waiver moves", () => {
  for (const year of [2019, 2020, 2022, 2023, 2024, 2025]) {
    const original = season(year);
    const history = buildTradeHistory(original);
    assert.equal(history.trades.length, history.total, String(year));
    for (const team of original.teams) {
      const count = history.trades.filter(({ sides }) => sides.some(({ id }) => id === team.team_id)).length;
      assert.equal(count, team.trades, `${year}, team ${team.team_id}`);
    }
  }
  const { trades } = buildTradeHistory(season(2022));
  assert.ok(trades.some(({ week, sides }) => week === 11 && sides.map(({ id }) => id).join("-") === "7-12"));
  assert.ok(!trades.some(({ week, sides }) => week === 11 && sides.map(({ id }) => id).join("-") === "3-7"));
});

test("keeps missing archival details distinct from zero trades", () => {
  assert.deepEqual(buildTradeHistory(season(2016)), { total: 10, trades: [] });
  const noTrades = season(2026);
  noTrades.teams = noTrades.teams.map((team) => ({ ...team, trades: 0 }));
  assert.deepEqual(buildTradeHistory(noTrades), { total: 0, trades: [] });
});

test("limits results to completed regular-season weeks and grades matching player samples", () => {
  const scores = (a, b) => [
    { team_id: 1, player_id: 22, player_name: "B", slot_position: "BE", points: a },
    { team_id: 2, player_id: 11, player_name: "A", points: b },
  ];
  const matchup = (week, home_score, away_score, is_playoff = false) =>
    ({ week, home_team_id: 1, away_team_id: 2, home_score, away_score, is_playoff });
  const { trades } = buildTradeHistory({
    settings: { reg_season_count: 4 },
    teams: [1, 2].map((team_id) => ({ team_id, trades: 1, wins: 1, losses: 1, ties: 1 })),
    matchups: [matchup(1, 90, 80), matchup(2, 110, 110), matchup(3, 95, 120), matchup(4, 100, 100), matchup(5, 200, 150, true)],
    box_scores: {
      1: [{ team_id: 1, player_id: 11 }, { team_id: 2, player_id: 22 }],
      2: scores(25, 10),
      3: scores(15, 0),
      4: scores(30, 50),
      5: scores(100, 100),
    },
  });
  assert.equal(trades.length, 1);
  const [trade] = trades;
  assert.equal(trade.week, 2);
  assert.deepEqual(trade.sides.map(({ wins, losses, ties, ppg }) => [wins, losses, ties, ppg]), [
    [0, 1, 1, 102.5], [1, 0, 1, 115],
  ]);
  assert.deepEqual(trade.sides.map(({ players }) => players.map(({ ppg, weeks }) => [ppg, weeks])), [
    [[20, 2]], [[5, 2]],
  ]);
  assert.deepEqual(trade.grade, { weeks: 2, difference: 15, winner: 0, label: "Clear win" });
});
