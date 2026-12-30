import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { useState } from "react";
import { Link, useLocation, useParams } from "react-router";
import { QrCode, Ticket } from "../components/Ticket";
import { Alert, Button, ButtonLink, Empty, errorText, LoadError, Skeleton, useTitle } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { CATEGORIES } from "../lib/categories";
import { dateTime, longDate, money, plural, time } from "../lib/format";

export function TicketPage() {
  const { reference = "" } = useParams();
  const justBooked = useLocation().state?.booked === true;
  const { data: b, error, refetch } = useQuery({ queryKey: ["booking", reference], queryFn: () => api.booking(reference) });
  const { data: event } = useQuery({ queryKey: ["event", b?.eventId], queryFn: () => api.event(b!.eventId), enabled: !!b });
  useTitle(b ? `Ticket for ${b.eventName}` : "Ticket");

  if (error instanceof ApiError && error.status === 404) {
    return <div className="page"><Empty title="No ticket here" action={<ButtonLink to="/tickets">My tickets</ButtonLink>}>{error.message}</Empty></div>;
  }
  if (error) return <div className="page"><LoadError error={error} retry={refetch} /></div>;
  if (!b) return <div className="page max-w-4xl! pt-16"><Skeleton className="h-12 w-2/3" /><Skeleton className="mt-8 h-80" /></div>;

  const cancelled = b.status === "CANCELLED";
  const past = +new Date(b.startsAt) <= Date.now();
  return (
    <div className="page max-w-5xl! pt-8">
      <Link to="/tickets" className="inline-flex min-h-11 items-center gap-2 font-semibold underline-offset-4 hover:underline"><ArrowLeft className="size-5" aria-hidden />My tickets</Link>
      <h1 className="display mt-4 text-4xl sm:text-6xl">{cancelled ? "Cancelled" : justBooked ? "You are going" : past ? "You were there" : "Your ticket"}</h1>
      <p role="status" className="mt-4 text-lg">
        {cancelled ? `${money(b.total)} was refunded on ${dateTime(b.cancelledAt!)}.`
          : justBooked ? "Your booking is confirmed. We have also put a note in your notifications."
          : past ? <>How was it? <Link className="font-semibold underline underline-offset-4" to={`/events/${b.eventId}`}>Write a review</Link></>
          : "Show the code at the entrance."}
      </p>

      <Ticket seed={b.reference} torn={justBooked && !cancelled} paper={cancelled || !event ? "bg-wash" : CATEGORIES[event.category].paper}
        className="mt-10 drop-shadow-[0_18px_24px_rgb(43_10_26/0.2)]" stubClass="md:w-72"
        stub={
          <div className="flex h-full flex-col items-center justify-center gap-4 p-7">
            {cancelled ? <p className="text-center font-semibold">This ticket is no longer valid.</p> : <QrCode text={b.reference} className="w-44 rounded-sm" />}
            <p className="num text-2xl font-bold">{b.reference}</p>
          </div>
        }>
        <div className="p-7 sm:p-10">
          <h2 className={`display text-3xl sm:text-4xl ${cancelled ? "line-through" : ""}`}>{b.eventName}</h2>
          <dl className="num mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2">
            <div><dt className="text-sm font-semibold">Date</dt><dd className="text-lg">{longDate(b.startsAt)}<br />{time(b.startsAt)}</dd></div>
            {event && <div><dt className="text-sm font-semibold">Venue</dt><dd className="text-lg">{event.venue}<br />{event.city}</dd></div>}
            <div><dt className="text-sm font-semibold">Tickets</dt><dd className="text-lg">{plural(b.quantity, "ticket")}, {b.categoryName}</dd></div>
            <div><dt className="text-sm font-semibold">Paid</dt><dd className="text-lg">{money(b.total)}<br /><span className="text-base">{money(b.discount)} member discount</span></dd></div>
          </dl>
        </div>
      </Ticket>

      {!cancelled && !past && (b.cancellable ? <Cancel reference={b.reference} quantity={b.quantity} total={b.total} />
        : <p className="mt-10 text-ink-soft">It is less than 24 hours to the start, so this booking can no longer be cancelled.</p>)}
    </div>
  );
}

function Cancel({ reference, quantity, total }: { reference: string; quantity: number; total: number }) {
  const [asking, setAsking] = useState(false);
  const cache = useQueryClient();
  const cancel = useMutation({
    mutationFn: () => api.cancelBooking(reference),
    onSuccess: (booking) => {
      cache.setQueryData(["booking", reference], booking);
      for (const key of ["bookings", "availability", "notifications"]) cache.invalidateQueries({ queryKey: [key] });
    },
  });
  if (!asking) return <Button kind="quiet" className="mt-10" onClick={() => setAsking(true)}>Cancel this booking</Button>;
  return (
    <section className="mt-10 max-w-xl rounded-sm bg-wash p-6">
      <h2 className="text-xl font-bold">Cancel {plural(quantity, "ticket")}?</h2>
      <p className="mt-2">You get {money(total)} back and the tickets go on sale again. This cannot be undone.</p>
      {cancel.error && <div className="mt-4"><Alert>{errorText(cancel.error)}</Alert></div>}
      <div className="mt-5 flex flex-wrap gap-3">
        <Button kind="danger" busy={cancel.isPending} onClick={() => cancel.mutate()}>Cancel booking</Button>
        <Button kind="ink" disabled={cancel.isPending} onClick={() => setAsking(false)}>Keep my tickets</Button>
      </div>
    </section>
  );
}
