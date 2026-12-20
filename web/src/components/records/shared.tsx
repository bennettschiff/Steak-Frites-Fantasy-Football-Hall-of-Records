"use client";

import Link from "next/link";
import { createContext, useContext } from "react";

export type SortDir = "asc" | "desc";

export const PlayoffSchedule = createContext<Record<number, number | null>>({});
const PLAYOFF_ROUNDS = ["First Round", "Semi-Finals", "Championship"];

export function GameWhen({ game }: { game: { year: number; week: number } }) {
  const regularWeeks = useContext(PlayoffSchedule)[game.year];
  const round = regularWeeks == null ? null : PLAYOFF_ROUNDS[game.week - regularWeeks - 1];

  return (
    <td className="px-3 py-2 text-xs font-semibold text-[#766d61] align-top whitespace-nowrap">
      <Link href={`/seasons/${game.year}`} className="hover:underline hover:text-[#123d35]">
        {game.year} {round ? <span className="block font-normal">{round}</span> : `W${game.week}`}
      </Link>
    </td>
  );
}

/** Keeps the record category visible above the column labels while rows scroll. */
export function RecordTableTitle({ children }: { children: React.ReactNode }) {
  return (
    <div className="sticky top-0 z-20 flex min-h-11 items-center border-b border-black/10 bg-[#f5f1e7] px-3 py-2.5 text-sm font-black shadow-[0_1px_0_rgba(0,0,0,0.04)]">
      {children}
    </div>
  );
}

/**
 * Renders a list of owner names as comma-separated links to /teams/[ownerId].
 * Falls back to plain text if ids are missing.
 */
export function OwnerNames({
  names,
  ids,
  className,
}: {
  names: string[];
  ids?: string[];
  className?: string;
}) {
  if (!names?.length) return <span className={className}>—</span>;
  return (
    <span className={className}>
      {names.map((n, i) => {
        const id = ids?.[i];
        return (
          <span key={`${id ?? n}-${i}`}>
            {i > 0 && ", "}
            {id ? (
              <Link
                href={`/teams/${encodeURIComponent(id)}`}
                className="hover:underline hover:text-[#123d35]"
              >
                {n}
              </Link>
            ) : (
              n
            )}
          </span>
        );
      })}
    </span>
  );
}

/** Sort indicator: small gold arrow when active, nothing when idle. */
export function SortMark({ active, dir }: { active: boolean; dir: SortDir }) {
  if (!active) return null;
  return (
    <span aria-hidden className="ml-1 text-[10px] text-[#8a6a22]">
      {dir === "asc" ? "▲" : "▼"}
    </span>
  );
}

/** Standard table header cell - clickable for sort, with subtle hover. */
export function SortHeader({
  label,
  align,
  active,
  dir,
  onClick,
  sortable = true,
}: {
  label: React.ReactNode;
  align?: "left" | "right";
  active: boolean;
  dir: SortDir;
  onClick: () => void;
  sortable?: boolean;
}) {
  return (
    <th
      onClick={sortable ? onClick : undefined}
      aria-sort={active ? (dir === "asc" ? "ascending" : "descending") : "none"}
      className={`px-3 py-3 text-xs font-black uppercase tracking-[0.14em] ${
        align === "right" ? "text-right" : ""
      } ${sortable ? "cursor-pointer select-none hover:text-[#123d35]" : ""} ${
        active ? "text-[#123d35]" : "text-[#5b554c]"
      }`}
    >
      <span className="inline-flex items-baseline">
        {label}
        <SortMark active={active} dir={dir} />
      </span>
    </th>
  );
}

/**
 * Shared comparator: number-aware, otherwise string locale compare.
 * Returns -1/0/1 from a vs b, caller flips for desc.
 */
export function cmp(a: number | string, b: number | string): number {
  if (typeof a === "number" && typeof b === "number") return a - b;
  return String(a).localeCompare(String(b));
}
