import { Fragment } from "react";
import Link from "next/link";
import { loadMeta, loadSeason } from "@/lib/data";
import { fmt } from "@/lib/format";
import { buildTradeHistory } from "@/lib/trades";

function tradeCount(count: number) {
  return `${count} ${count === 1 ? "trade" : "trades"}`;
}

export function TradeHistory({ year }: { year: number }) {
  const meta = loadMeta();
  const season = loadSeason(year);
  const excluded = meta.excluded_record_years?.[String(year)];
  const { total, trades } = buildTradeHistory(season);

  return (
    <div className="space-y-6">
      <header className="club-panel rounded-xl p-5 sm:p-8">
        <h1 className="text-4xl font-black tracking-tight sm:text-5xl">Trade History</h1>
        <p className="mt-3 text-sm leading-relaxed text-[#f7edda]/85">
          See who moved, how each team played afterward, and which package put up more points.
        </p>
      </header>

      <nav aria-label="Trade seasons" className="premium-panel flex flex-wrap gap-1.5 rounded-xl p-3">
        {[...meta.years].reverse().map((option) => (
          <Link
            key={option}
            href={option === meta.current_year ? "/trades" : `/trades/${option}`}
            prefetch={false}
            scroll={false}
            aria-current={option === year ? "page" : undefined}
            className={`rounded-lg px-3 py-2 text-sm font-bold tabular-nums focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#123d35] ${
              option === year ? "bg-[#123d35] text-[#fffaf0]" : "text-[#5c5549] hover:bg-[#123d35]/10"
            }`}
          >
            {option}
          </Link>
        ))}
      </nav>

      <section aria-labelledby="trade-season-title" className="space-y-4">
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <h2 id="trade-season-title" className="text-2xl font-black tracking-tight">{year} Trades</h2>
          {!excluded && total > 0 && (
            <span className="badge badge-gold">
              {trades.length === total ? `${tradeCount(total)} reconstructed` : `${trades.length} of ${total} reconstructed`}
            </span>
          )}
        </div>

        {excluded ? (
          <p className="premium-panel rounded-xl p-5 text-sm leading-relaxed">
            The league played on Sleeper this year. The trade archive doesn’t have that season’s transactions.
          </p>
        ) : total === 0 ? (
          <div className="premium-panel rounded-xl p-5 text-sm leading-relaxed">
            <p>ESPN reports no completed trades for this season.</p>
            {year === meta.current_year && meta.years.includes(year - 1) && (
              <Link href={`/trades/${year - 1}`} className="mt-2 inline-block font-bold text-[#123d35] underline underline-offset-4">
                View {year - 1} trades
              </Link>
            )}
          </div>
        ) : trades.length === 0 ? (
          <p className="premium-panel rounded-xl p-5 text-sm leading-relaxed">
            ESPN reports {tradeCount(total)}, but the archived weekly rosters don’t identify the deals.
          </p>
        ) : (
          <>
            <p className="max-w-4xl text-sm leading-relaxed text-[#5c5549]">
              The table shows the week each swap first appears and results through the last completed regular-season game.
            </p>
            {trades.length < total && (
              <p className="text-sm font-semibold text-[#5c5549]">
                Some deals could not be identified from the archived rosters.
              </p>
            )}
            <p className="text-xs font-semibold text-[#6f6a60] sm:hidden">Scroll the table for results and grades →</p>
            <div className="table-shell rounded-xl focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#123d35]" role="region" aria-label={`${year} trade table`} tabIndex={0}>
              <table className="w-full min-w-[680px] text-sm">
                <thead className="text-left">
                  <tr>
                    <th scope="col" className="w-20 px-4 py-3">Week</th>
                    <th scope="col" className="px-4 py-3">Team &amp; players received</th>
                    <th scope="col" className="px-4 py-3">Team after trade</th>
                    <th scope="col" className="px-4 py-3">Hindsight grade</th>
                  </tr>
                </thead>
                <tbody>
                  {trades.map(({ week, sides, grade }) => (
                    <Fragment key={`${week}-${sides.map((side) => side.id).join("-")}`}>
                      {sides.map((side, index) => (
                        <tr key={side.id} className={index === 0 ? "*:border-t-2 *:border-[#ded4bf]" : "*:border-t *:border-[#eee8da]"}>
                          {index === 0 && (
                            <td rowSpan={2} className="px-4 py-4 align-top font-black tabular-nums text-[#123d35]">
                              {week}
                            </td>
                          )}
                          <th scope="row" className="px-4 py-3 text-left align-top">
                            <div className="font-black text-[#123d35]">{side.name}</div>
                            <ul className="mt-1.5 space-y-1 font-medium text-[#5c5549]">
                              {side.players.map((player) => (
                                <li className="flex flex-wrap items-baseline gap-x-2" key={player.id}>
                                  <span>{player.name}</span>
                                  <span className="text-xs tabular-nums">
                                    {player.ppg === null ? "PPG unavailable" : `${fmt.pts(player.ppg)} PPG · ${player.weeks} wk`}
                                  </span>
                                </li>
                              ))}
                            </ul>
                          </th>
                          <td className="px-4 py-3 align-top tabular-nums">
                            <div className="font-black">{side.ppg === null ? "—" : fmt.record(side.wins, side.losses, side.ties)}</div>
                            <div className="mt-1 whitespace-nowrap text-xs text-[#5c5549]">
                              {side.ppg === null ? "No completed games" : `${fmt.pts(side.ppg)} PPG`}
                            </div>
                          </td>
                          {index === 0 && (
                            <td rowSpan={2} className="w-44 px-4 py-4 align-top">
                              <span className={`badge ${grade?.winner != null ? "badge-green" : "badge-gold"}`}>
                                {grade?.label ?? "Incomplete"}
                              </span>
                              <div className="mt-1.5 text-xs leading-relaxed text-[#5c5549]">
                                {grade?.winner != null
                                  ? `${sides[grade.winner].name} +${fmt.pts(grade.difference)} PPG`
                                  : grade ? `${fmt.pts(grade.difference)} PPG apart` : "Fewer than 2 shared weeks"}
                                {grade && <div>{grade.weeks} shared weeks</div>}
                              </div>
                            </td>
                          )}
                        </tr>
                      ))}
                    </Fragment>
                  ))}
                </tbody>
              </table>
            </div>
            <details className="premium-panel rounded-xl px-4 py-3 text-sm text-[#5c5549]">
              <summary className="cursor-pointer font-bold text-[#123d35]">How trades and grades are calculated</summary>
              <div className="mt-2 max-w-4xl space-y-2 leading-relaxed">
                <p>
                  Trades are reconstructed from reciprocal roster changes and ESPN team trade totals. Player PPG uses
                  recorded roster weeks, including bench and zero-point weeks.
                </p>
                <p>
                  Hindsight grades compare each package’s combined player PPG over at least two weeks with scores for
                  every player. Under 3 PPG is even, 3 to under 10 is a slight edge, and 10 or more is a clear win.
                </p>
              </div>
            </details>
          </>
        )}
      </section>
    </div>
  );
}
