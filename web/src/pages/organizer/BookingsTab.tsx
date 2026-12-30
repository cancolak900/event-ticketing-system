import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router";
import { Empty, LoadError, Pager, Skeleton } from "../../components/ui";
import { api } from "../../lib/api";
import { dateTime, money, plural } from "../../lib/format";
import { useManagedEvent } from "./ManageEvent";

export function BookingsTab() {
  const event = useManagedEvent();
  const [params, setParams] = useSearchParams();
  const page = Number(params.get("page")) || 1;
  const { data, error, refetch } = useQuery({
    queryKey: ["event-bookings", event.id, page], queryFn: () => api.eventBookings(event.id, page), placeholderData: keepPreviousData, staleTime: 0,
  });
  if (error) return <LoadError error={error} retry={refetch} />;
  if (!data) return <Skeleton className="h-64" />;
  if (data.totalItems === 0) return <Empty title="No bookings yet">They appear here as soon as the first ticket is sold.</Empty>;
  const cell = "px-3 py-3.5 first:pl-0 last:pr-0";
  return (
    <>
      <p className="mb-5 text-lg font-semibold">{plural(data.totalItems, "booking")}</p>
      <div className="overflow-x-auto">
        <table className="num w-full min-w-[46rem] text-left">
          <thead><tr className="border-b-2 border-ink text-sm">
            {["Reference", "Event date", "Tickets", "Booked", "Status"].map((h) => <th key={h} scope="col" className={cell}>{h}</th>)}
            <th scope="col" className={cell + " text-right"}>Paid</th>
          </tr></thead>
          <tbody className="divide-y divide-line">
            {data.items.map((b) => (
              <tr key={b.reference} className={b.status === "CANCELLED" ? "text-ink-soft" : ""}>
                <th scope="row" className={cell}>{b.reference}</th>
                <td className={cell}>{dateTime(b.startsAt)}</td>
                <td className={cell}>{b.quantity} × {b.categoryName}</td>
                <td className={cell}>{dateTime(b.createdAt)}</td>
                <td className={cell}>{b.status === "CANCELLED" ? "Cancelled" : "Confirmed"}</td>
                <td className={cell + " text-right font-semibold"}>{b.status === "CANCELLED" ? <s>{money(b.total)}</s> : money(b.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pager page={page} pages={data.totalPages} onPage={(p) => setParams({ page: String(p) })} />
    </>
  );
}
