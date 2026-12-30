import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { useRef } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { Ticket } from "../components/Ticket";
import { Alert, Button, ButtonLink, Empty, errorText, LoadError, Skeleton, useTitle } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { CATEGORIES } from "../lib/categories";
import { longDate, money, plural, time } from "../lib/format";

export function CheckoutPage() {
  useTitle("Confirm your booking");
  const { id = "" } = useParams();
  const [params] = useSearchParams();
  const categoryId = params.get("category") ?? "";
  const quantity = Number(params.get("quantity")) || 1;
  const navigate = useNavigate();
  const cache = useQueryClient();

  const event = useQuery({ queryKey: ["event", id], queryFn: () => api.event(id) });
  const dates = useQuery({ queryKey: ["availability", id], queryFn: () => api.availability(id) });
  const quote = useQuery({ queryKey: ["quote", categoryId, quantity], queryFn: () => api.quote(categoryId, quantity), staleTime: 0, gcTime: 0 });

  // One key per attempt: pressing the button again after a lost connection returns the same booking.
  const attempt = useRef(crypto.randomUUID());
  const book = useMutation({
    mutationFn: () => api.book({ categoryId, quantity, expectedTotal: quote.data!.total }, attempt.current),
    onSuccess: (booking) => {
      for (const key of ["bookings", "availability", "notifications"]) cache.invalidateQueries({ queryKey: [key] });
      cache.setQueryData(["booking", booking.reference], booking);
      navigate(`/tickets/${booking.reference}`, { state: { booked: true }, replace: true });
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) {
        attempt.current = crypto.randomUUID();
        cache.invalidateQueries({ queryKey: ["availability", id] });
        quote.refetch();
      }
    },
  });

  const back = <ButtonLink to={`/events/${id}`}>Choose other tickets</ButtonLink>;
  const refusal = event.error ?? quote.error;
  if (refusal instanceof ApiError && [404, 409, 422].includes(refusal.status)) {
    return <div className="page"><Empty title="These tickets cannot be booked" action={back}>{refusal.message}</Empty></div>;
  }
  const failed = [event, dates, quote].find((q) => q.error);
  if (failed) return <div className="page"><LoadError error={failed.error} retry={failed.refetch} /></div>;

  const date = dates.data?.find((o) => o.categories.some((c) => c.id === categoryId));
  const category = date?.categories.find((c) => c.id === categoryId);
  if (!event.data || !quote.data || !dates.data) return <div className="page max-w-4xl! pt-16"><Skeleton className="h-12 w-2/3" /><Skeleton className="mt-8 h-80" /></div>;
  if (!date || !category) return <div className="page"><Empty title="These tickets are gone" action={back}>This ticket type is no longer offered.</Empty></div>;

  const q = quote.data;
  const problem = book.error instanceof ApiError ? book.error : null;
  const soldOut = q.available < quantity;

  return (
    <div className="page max-w-4xl! pt-8">
      <Link to={`/events/${id}`} className="inline-flex min-h-11 items-center gap-2 font-semibold underline-offset-4 hover:underline"><ArrowLeft className="size-5" aria-hidden />Change tickets</Link>
      <h1 className="display mt-4 text-4xl sm:text-6xl">Check your ticket</h1>
      <Ticket seed={categoryId} paper={CATEGORIES[event.data.category].paper} className="mt-8 drop-shadow-[0_16px_22px_rgb(43_10_26/0.18)]" stubClass="md:w-72"
        stub={
          <div className="flex h-full flex-col justify-between gap-6 p-7">
            <dl className="num space-y-2">
              <div className="flex justify-between gap-4"><dt>{quantity} × {money(q.unitPrice)}</dt><dd>{money(q.subtotal)}</dd></div>
              <div className="flex justify-between gap-4"><dt>Member discount</dt><dd>−{money(q.discount)}</dd></div>
              <div className="flex items-baseline justify-between gap-4 border-t-2 border-ink pt-3 font-bold"><dt>Total</dt><dd className="text-3xl">{money(q.total)}</dd></div>
            </dl>
            {!soldOut && <Button className="w-full" busy={book.isPending || quote.isFetching} onClick={() => book.mutate()}>
              {book.isPending ? "Booking" : problem?.code === "PRICE_CHANGED" ? "Accept and book" : "Confirm booking"}
            </Button>}
          </div>
        }>
        <div className="p-7 sm:p-9">
          <h2 className="text-3xl leading-tight font-bold">{event.data.name}</h2>
          <dl className="mt-6 grid gap-5 sm:grid-cols-2">
            <div><dt className="text-sm font-semibold">Date</dt><dd className="text-lg">{longDate(date.startsAt)}<br />{time(date.startsAt)}</dd></div>
            <div><dt className="text-sm font-semibold">Venue</dt><dd className="text-lg">{event.data.venue}<br />{event.data.city}</dd></div>
            <div><dt className="text-sm font-semibold">Tickets</dt><dd className="num text-lg">{plural(quantity, "ticket")}, {category.name}</dd></div>
          </dl>
        </div>
      </Ticket>

      <div className="mt-8 space-y-4">
        {soldOut || problem?.code === "NOT_ENOUGH_TICKETS" ? (
          <Alert title={q.available === 0 ? "Sold out while you were deciding" : `Only ${plural(q.available, "ticket")} left`}>
            Nothing was booked. <Link to={`/events/${id}`} className="font-semibold underline">Choose other tickets</Link>
          </Alert>
        ) : problem?.code === "PRICE_CHANGED" ? (
          <Alert title="The price has changed">Nothing was booked. The new total is on the ticket above.</Alert>
        ) : book.error && (
          <Alert title="Your booking did not go through">{errorText(book.error)}{problem && problem.status !== 409 && " You can press the button again: you will never be booked twice."}</Alert>
        )}
        <p className="max-w-[65ch] text-ink-soft">Payment is simulated, so no card is needed. {+new Date(date.startsAt) - Date.now() > 24 * 3600_000
          ? "You can cancel for a full refund until 24 hours before the start."
          : "This date is less than 24 hours away, so the booking cannot be cancelled."}</p>
      </div>
    </div>
  );
}
