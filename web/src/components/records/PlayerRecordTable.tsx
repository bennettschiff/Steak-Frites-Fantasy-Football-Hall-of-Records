import { fmt } from "@/lib/format";
import type { PlayerPerformance } from "@/lib/types";
import { GameWhen, OwnerNames, RecordTableTitle } from "./shared";

export default function PlayerRecordTable({
  title,
  rows,
  metric = "points",
}: {
  title: string;
  rows: PlayerPerformance[];
  metric?: "points" | "share";
}) {
  return (
    <div className="table-shell max-h-[420px] overflow-y-auto rounded-lg">
      <RecordTableTitle>{title}</RecordTableTitle>
      <table className="player-record-table min-w-full text-sm">
        <thead className="sticky top-11 z-10">
          <tr>
            <th className="px-3 py-3 text-left text-xs font-black uppercase tracking-[0.14em]">Rank</th>
            <th className="px-3 py-3 text-left text-xs font-black uppercase tracking-[0.14em]">Player</th>
            <th className="px-3 py-3 text-left text-xs font-black uppercase tracking-[0.14em]">When</th>
            <th className="player-team px-3 py-3 text-left text-xs font-black uppercase tracking-[0.14em]">Fantasy Team</th>
            <th className="px-3 py-3 text-right text-xs font-black uppercase tracking-[0.14em]">
              {metric === "share" ? "Share" : "Pts"}
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={`${row.year}-${row.week}-${row.player_id}-${row.team_id}`} className="border-t border-black/5">
              <td className="px-3 py-2.5 align-top">
                <span className="rank-medal" data-rank={index + 1}>{index + 1}</span>
              </td>
              <td className="px-3 py-2.5 align-top">
                <div className="font-bold">{row.player_name}</div>
                <div className="text-[11px] text-[#766d61]">
                  {[row.position, row.pro_team].filter(Boolean).join(" · ")}
                </div>
              </td>
              <GameWhen game={{ year: row.year, week: row.week }} />
              <td className="player-team px-3 py-2.5 align-top">
                <OwnerNames names={row.owner_names} ids={row.owner_ids} className="font-bold" />
                <div className="text-[11px] text-[#766d61]">{row.team_name ?? "—"}</div>
              </td>
              <td className="px-3 py-2.5 text-right align-top font-black tabular-nums">
                {metric === "share" && row.team_share != null
                  ? `${(row.team_share * 100).toFixed(1)}%`
                  : fmt.pts(row.points)}
                {metric === "share" && (
                  <div className="text-[10px] font-semibold text-[#766d61]">{fmt.pts(row.points)} pts</div>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
