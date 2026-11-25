import type { Season, Team } from "./types";

type Player = { id: number; name: string };
type Transfer = { from: number; to: number; player: Player };
type Swap = { week: number; teamIds: [number, number]; transfers: Transfer[] };

function findSwaps(season: Season, throughWeek: number): Swap[] {
  const swaps: Swap[] = [];
  for (let week = 2; week <= throughWeek; week++) {
    const previous = new Map(
      (season.box_scores[week - 1] ?? []).map((row) => [row.player_id, row.team_id]),
    );
    const pairs = new Map<string, Swap>();
    for (const row of season.box_scores[week] ?? []) {
      const from = previous.get(row.player_id);
      const to = row.team_id;
      if (from == null || to == null || from === to || row.player_id == null) continue;

      const teamIds: Swap["teamIds"] = [Math.min(from, to), Math.max(from, to)];
      const key = teamIds.join("-");
      const swap = pairs.get(key) ?? { week, teamIds, transfers: [] };
      swap.transfers.push({
        from, to, player: { id: row.player_id, name: row.player_name ?? `Player #${row.player_id}` },
      });
      pairs.set(key, swap);
    }
    // One-way roster changes can be waiver pickups. Require a reciprocal move.
    for (const swap of pairs.values()) {
      if (new Set(swap.transfers.map(({ from }) => from)).size === 2) swaps.push(swap);
    }
  }
  return swaps;
}

function reconcileSwaps(swaps: Swap[], teams: Team[]): Swap[] {
  const remaining = new Map(teams.map((team) => [team.team_id, team.trades]));
  const accepted: Swap[] = [];
  let candidates = swaps;
  // Each pass either accepts at least one candidate or stops at an ambiguity.
  for (let pass = 0; pass < swaps.length; pass++) {
    candidates = candidates.filter(({ teamIds }) => teamIds.every((id) => (remaining.get(id) ?? 0) > 0));
    const options = new Map<number, number>();
    for (const { teamIds } of candidates) {
      for (const id of teamIds) options.set(id, (options.get(id) ?? 0) + 1);
    }
    const forced = candidates.filter(({ teamIds }) => teamIds.some((id) => options.get(id) === remaining.get(id)));
    if (forced.length === 0) break;
    const required = new Map<number, number>();
    for (const { teamIds } of forced) {
      for (const id of teamIds) required.set(id, (required.get(id) ?? 0) + 1);
    }
    if ([...required].some(([id, count]) => count > (remaining.get(id) ?? 0))) break;

    for (const [id, count] of required) remaining.set(id, (remaining.get(id) ?? 0) - count);
    accepted.push(...forced);
    const used = new Set(forced);
    candidates = candidates.filter((swap) => !used.has(swap));
  }
  return accepted.sort((a, b) => b.week - a.week || a.teamIds[0] - b.teamIds[0]);
}

function grade(weeks: number[], packages: Player[][], points: Map<number, Map<number, number>>) {
  const players = packages.flat();
  const commonWeeks = weeks.filter((week) => players.every(({ id }) => points.get(week)?.has(id)));
  if (commonWeeks.length < 2) return null;

  const packagePoints = packages.map((group) => commonWeeks.reduce((total, week) =>
    total + group.reduce((sum, { id }) => sum + (points.get(week)?.get(id) ?? 0), 0), 0));
  const margin = (packagePoints[0] - packagePoints[1]) / commonWeeks.length;
  const difference = Math.abs(margin);
  return {
    weeks: commonWeeks.length,
    difference,
    winner: difference < 3 ? null : margin > 0 ? 0 : 1,
    label: difference < 3 ? "Even deal" : difference < 10 ? "Slight edge" : "Clear win",
  };
}

export function buildTradeHistory(season: Season) {
  const total = season.teams.reduce((sum, team) => sum + team.trades, 0) / 2;
  const throughWeek = Math.min(
    season.settings.reg_season_count ?? Infinity,
    Math.max(0, ...season.teams.map((team) => team.wins + team.losses + team.ties)),
  );
  const games = season.matchups.flatMap((matchup) =>
    !matchup.is_playoff && matchup.week <= throughWeek &&
    matchup.home_team_id != null && matchup.away_team_id != null &&
    matchup.home_score != null && matchup.away_score != null &&
    (matchup.home_score !== 0 || matchup.away_score !== 0)
      ? [{ ...matchup, home_score: matchup.home_score, away_score: matchup.away_score }]
      : [],
  );
  const teams = new Map(season.teams.map((team) => [team.team_id, team]));
  const points = new Map<number, Map<number, number>>();
  for (const week of new Set(games.map((game) => game.week))) {
    const scores = new Map<number, number>();
    for (const row of season.box_scores[week] ?? []) {
      if (row.player_id != null) scores.set(row.player_id, row.points);
    }
    points.set(week, scores);
  }

  const trades = reconcileSwaps(findSwaps(season, throughWeek), season.teams).map((swap) => {
    const weeks = [...points.keys()].filter((week) => week >= swap.week);
    const packages = swap.teamIds.map((id) => swap.transfers.filter(({ to }) => to === id).map(({ player }) => player));
    const sides = swap.teamIds.map((id, index) => {
      const team = teams.get(id);
      let wins = 0;
      let losses = 0;
      let ties = 0;
      let totalPoints = 0;
      for (const game of games) {
        if (game.week < swap.week) continue;
        const isHome = game.home_team_id === id;
        if (!isHome && game.away_team_id !== id) continue;
        const score = isHome ? game.home_score : game.away_score;
        const opponent = isHome ? game.away_score : game.home_score;
        totalPoints += score;
        if (score > opponent) wins++;
        else if (score < opponent) losses++;
        else ties++;
      }
      const played = wins + losses + ties;
      const players = packages[index].map((player) => {
        const scores = weeks.flatMap((week) => points.get(week)?.get(player.id) ?? []);
        return {
          ...player,
          weeks: scores.length,
          ppg: scores.length ? scores.reduce((sum, score) => sum + score, 0) / scores.length : null,
        };
      });
      return {
        id, name: team?.name || `Team ${id}`,
        wins, losses, ties, ppg: played ? totalPoints / played : null, players,
      };
    });
    return { week: swap.week, sides, grade: grade(weeks, packages, points) };
  });
  return { total, trades };
}
