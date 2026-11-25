import { notFound } from "next/navigation";
import { loadMeta } from "@/lib/data";
import { TradeHistory } from "../TradeHistory";

export const dynamicParams = false;

export function generateStaticParams() {
  return loadMeta().years.map((year) => ({ year: String(year) }));
}

export async function generateMetadata({ params }: PageProps<"/trades/[year]">) {
  return { title: `${(await params).year} Trade History | Steak Frites` };
}

export default async function TradesSeasonPage({ params }: PageProps<"/trades/[year]">) {
  const year = Number((await params).year);
  if (!loadMeta().years.includes(year)) notFound();
  return <TradeHistory year={year} />;
}
