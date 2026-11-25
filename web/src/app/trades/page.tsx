import { loadMeta } from "@/lib/data";
import { TradeHistory } from "./TradeHistory";

export const metadata = { title: "Trade History | Steak Frites" };

export default function TradesPage() {
  return <TradeHistory year={loadMeta().current_year} />;
}
