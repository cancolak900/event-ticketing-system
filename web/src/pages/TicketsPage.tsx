import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router";
import { Link } from "react-router";
import { Ticket } from "../components/Ticket";
import { ButtonLink, Empty, LoadError, Pager, Skeleton, useTitle } from "../components/ui";
import { api } from "../lib/api";
import { CATEGORIES } from "../lib/categories";
import { day, month, plural, time, weekday } from "../lib/format";
import type { Booking } from "../lib/types";

export function TicketsPage() {
  useTitle("My tickets");
  const [params, setParams] = useSearchParams();
  const page = Number(params.get("page")) || 1;
  const { data, error, refetch } = useQuery({ queryKey: ["bookings", page], queryFn: () => api.bookings(page) });

  const now = Date.now();
  const active = data?.items.filter((b) => b.status === "CONFIRMED") ?? [];
  const groups: [string, Booking[]][] = [
    ["Coming up", active.filter((b) => +new Date(b.startsAt) > now).sort((a, b) => +new Date(a.startsAt) - +new Date(b.startsAt))],
    ["Past", active.filter((b) => +new Date(b.startsAt) <= now)],
    ["Cancelled", data?.items.filter((b) => b.status === "CANCELLED") ?? []],
  ];

  return (
    <div className="page max-w-5xl! pt-12">
      <h1 className="display text-4xl sm:text-6xl">My tickets</h1>
      {error ? <LoadError error={error} retry={refetch} />
        : !data ? <div className="mt-10 space-y-5"><Skeleton className="h-40" /><Skeleton className="h-40" /></div>
        : data.totalItems === 0 ? (
          <Empty title="Your drawer is empty" action={<ButtonLink to="/events">Find events</ButtonLink>}>Every ticket you book is kept here, with its reference and QR code.</Empty>
        ) : groups.map(([title, bookings]) => bookings.length > 0 && (
          <section key={title} className="mt-12">
            <h2 className="mb-5 text-2xl font-bold">{title}</h2>
            <ul className="space-y-5">{bookings.map((b) => <li key={b.reference}><BookingRow booking={b} /></li>)}</ul>
          </section>
        ))}
      {data && <Pager page={page} pages={data.totalPages} onPage={(p) => setParams({ page: String(p) })} />}
    </div>
  );
}

function BookingRow({ booking: b }: { booking: Booking }) {
  const { data: event } = useQuery({ queryKey: ["event", b.eventId], queryFn: () => api.event(b.eventId), staleTime: 300_000 });
  const live = b.status === "CONFIRMED" && +new Date(b.startsAt) > Date.now();
  return (
    <Link to={`/tickets/${b.reference}`} className="group block rounded-sm">
      <Ticket seed={b.reference} paper={live && event ? CATEGORIES[event.category].paper : "bg-wash"}
        stub={
          <div className="flex h-full items-center justify-between gap-2 px-6 py-4 md:flex-col md:items-start md:justify-center">
            <span className="num text-lg font-bold">{b.reference}</span>
            <span className="text-sm font-semibold underline-offset-4 group-hover:underline">{b.status === "CANCELLED" ? "Refunded" : live ? "Show ticket" : "Details"}</span>
          </div>
        }>
        <div className={`grid grid-cols-[5rem_1fr] items-center gap-5 p-6 sm:grid-cols-[8rem_1fr] sm:gap-8 ${b.status === "CANCELLED" ? "text-ink-soft" : ""}`}>
          <p className="num"><span className="display block text-4xl sm:text-5xl">{day(b.startsAt)}</span><span className="font-semibold">{month(b.startsAt)}, {weekday(b.startsAt)}</span></p>
          <div className="min-w-0">
            <h3 className={`text-xl leading-tight font-bold sm:text-2xl ${b.status === "CANCELLED" ? "line-through" : ""}`}>{b.eventName}</h3>
            <p className="num mt-1.5">{time(b.startsAt)}{event && `, ${event.venue}, ${event.city}`}</p>
            <p className="num">{plural(b.quantity, "ticket")}, {b.categoryName}</p>
          </div>
        </div>
      </Ticket>
    </Link>
  );
}
