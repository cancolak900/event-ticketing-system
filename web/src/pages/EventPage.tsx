import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MapPin, Minus, Plus } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { Guilloche } from "../components/Guilloche";
import { Poster } from "../components/Poster";
import { Ticket } from "../components/Ticket";
import { Alert, Button, ButtonLink, Empty, errorText, Field, LoadError, Rating, Skeleton, Stars, useTitle } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { CATEGORIES } from "../lib/categories";
import { dateTime, day, money, month, plural, shortDate, time, weekday } from "../lib/format";
import type { EventDetail, Occurrence, TicketCategory } from "../lib/types";

export function EventPage() {
  const { id = "" } = useParams();
  const { data: event, error, refetch } = useQuery({ queryKey: ["event", id], queryFn: () => api.event(id) });
  useTitle(event?.name ?? "Event");

  if (error instanceof ApiError && error.status === 404) {
    return <div className="page"><Empty title="This event is not on sale" action={<ButtonLink to="/events">Find events</ButtonLink>}>It may have been removed by its organizer.</Empty></div>;
  }
  if (error) return <div className="page"><LoadError error={error} retry={refetch} /></div>;
  if (!event) return <LoadingEvent />;

  return (
    <>
      <div className={`relative ${CATEGORIES[event.category].paper}`}>
        <div className="absolute inset-0 overflow-hidden"><Guilloche seed={event.name} className="-top-40 -right-24 w-[42rem] opacity-20" /></div>
        <div className="page relative grid gap-x-14 gap-y-8 pt-8 pb-10 md:grid-cols-[minmax(0,19rem)_1fr] md:pt-12 md:pb-14 lg:grid-cols-[minmax(0,24rem)_1fr]">
          <div className="max-md:max-w-60"><Poster event={event} eager shared className="rounded-sm shadow-[0_24px_40px_-16px_rgb(43_10_26/0.5)] md:absolute md:w-[19rem] lg:w-[24rem]" /></div>
          <div className="min-w-0 md:min-h-64">
            <h1 className="display text-[clamp(2.25rem,5vw,4.5rem)] text-wrap wrap-break-word">{event.name}</h1>
            <p className="mt-6 flex items-start gap-2 text-lg font-semibold"><MapPin className="mt-0.5 size-6 shrink-0" aria-hidden />{event.venue}, {event.city}</p>
            <div className="mt-3 text-lg"><Rating value={event.rating} count={event.reviewCount} className="text-ink!" /></div>
          </div>
        </div>
      </div>
      <div className="page grid gap-x-14 pt-10 md:grid-cols-[minmax(0,19rem)_1fr] lg:grid-cols-[minmax(0,24rem)_1fr]">
        {/* The poster hangs down into this column. */}
        <div className="md:pt-32 max-md:order-2 max-md:pt-12 lg:pt-56">
          {event.description && (
            <>
              <h2 className="text-xl font-bold">About this event</h2>
              <p className="mt-3 max-w-[65ch] leading-relaxed whitespace-pre-line">{event.description}</p>
            </>
          )}
        </div>
        <div className="min-w-0"><Booking event={event} /></div>
      </div>
      <Reviews event={event} />
    </>
  );
}

function LoadingEvent() {
  return (
    <div aria-busy>
      <div className="bg-wash">
        <div className="page grid gap-14 py-12 md:grid-cols-[24rem_1fr]">
          <Skeleton className="aspect-[4/5]" />
          <div><Skeleton className="h-16 w-4/5" /><Skeleton className="mt-6 h-7 w-1/2" /></div>
        </div>
      </div>
    </div>
  );
}

function salesNote(o: Occurrence): string | null {
  const now = Date.now();
  if (now >= +new Date(o.startsAt)) return "This date has passed.";
  if (now < +new Date(o.salesOpenAt)) return `Tickets go on sale on ${dateTime(o.salesOpenAt)}.`;
  if (now >= +new Date(o.salesCloseAt)) return "Ticket sales for this date have ended.";
  return null;
}

function Booking({ event }: { event: EventDetail }) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const { data, error, refetch } = useQuery({ queryKey: ["availability", event.id], queryFn: () => api.availability(event.id), staleTime: 5_000 });
  const [dateId, setDateId] = useState<string>();
  const [categoryId, setCategoryId] = useState<string>();
  const [quantity, setQuantity] = useState(1);

  if (error) return <Alert title="Ticket sales are not available right now">{errorText(error)} <button type="button" className="font-semibold underline" onClick={() => refetch()}>Try again</button></Alert>;
  if (!data) return <Skeleton className="h-96" />;
  const dates = data.filter((o) => +new Date(o.startsAt) > Date.now());
  if (dates.length === 0) {
    return <div><h2 className="display text-3xl">No dates on sale</h2><p className="mt-3 text-lg text-ink-soft">There is no upcoming date for this event right now.</p></div>;
  }

  const date = dates.find((o) => o.id === dateId) ?? dates.find((o) => o.onSale && o.categories.some((c) => c.available > 0)) ?? dates[0];
  const inStock = (c: TicketCategory) => c.available > 0;
  const chosen = date.categories.find((c) => c.id === categoryId && inStock(c)) ?? date.categories.find(inStock);
  const limit = Math.min(10, chosen?.available ?? 0);
  const count = Math.max(1, Math.min(quantity, limit));
  const note = salesNote(date) ?? (chosen ? null : date.categories.length ? "All tickets for this date are sold." : "Tickets for this date have not been added yet.");
  const unit = chosen ? (user ? chosen.memberPrice : chosen.price) : 0;
  const step = "inline-flex size-12 items-center justify-center rounded-md ring-2 ring-ink ring-inset transition-colors hover:bg-ink hover:text-white disabled:pointer-events-none disabled:opacity-35";

  return (
    <section aria-label="Tickets">
      <h2 className="display text-3xl sm:text-4xl">Choose your tickets</h2>
      <fieldset className="mt-6">
        <legend className="mb-2 font-semibold">Date</legend>
        <div className="flex flex-wrap gap-3">
          {dates.map((o) => {
            const on = o.id === date.id;
            const soldOut = o.categories.length > 0 && !o.categories.some(inStock);
            return (
              <label key={o.id} className={`num flex min-w-24 cursor-pointer flex-col rounded-md px-4 py-3 ring-inset transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-green ${on ? "bg-ink text-white" : "ring-1 ring-ink/45 hover:bg-wash"}`}>
                <input type="radio" name="date" className="sr-only" checked={on} onChange={() => setDateId(o.id)} />
                <span className="text-sm">{weekday(o.startsAt)}</span>
                <span className="text-xl font-bold">{day(o.startsAt)} {month(o.startsAt)}</span>
                <span className="text-sm">{soldOut ? "Sold out" : time(o.startsAt)}</span>
              </label>
            );
          })}
        </div>
      </fieldset>

      <Ticket seed={date.id} paper={CATEGORIES[event.category].paper} className="mt-7" stubClass="lg:w-64 md:w-52"
        stub={
          <div className="flex h-full flex-col justify-between gap-5 p-6">
            <div aria-live="polite">
              <p className="text-sm font-semibold">{chosen ? `${plural(count, "ticket")}, ${chosen.name}` : "No tickets"}</p>
              <p className="num mt-1 text-4xl font-bold">{money(unit * count)}</p>
              {chosen && (user && !user.organizer
                ? <p className="num mt-2 text-sm">You save {money((chosen.price - chosen.memberPrice) * count)} as a member</p>
                : !user && <p className="num mt-2 text-sm">Sign in and pay {money(chosen.memberPrice * count)}</p>)}
            </div>
            {user?.organizer
              ? <p className="text-sm font-semibold">Organizer accounts cannot book tickets.</p>
              : <Button className="w-full" disabled={!!note || !chosen}
                  onClick={() => navigate(`/events/${event.id}/book?category=${chosen!.id}&quantity=${count}`)}>
                  {user ? "Continue" : "Sign in to book"}
                </Button>}
          </div>
        }>
        <div className="space-y-6 p-6 sm:p-7">
          {note && <p role="status" className="font-bold">{note}</p>}
          {date.categories.length > 0 && (
            <fieldset>
              <legend className="mb-1 font-semibold">Ticket type</legend>
              <div className="divide-y divide-ink/25">
                {date.categories.map((c) => (
                  <label key={c.id} className={`flex min-h-16 items-center gap-4 py-3 ${inStock(c) ? "cursor-pointer" : "opacity-60"}`}>
                    <input type="radio" name="ticket" className="size-5 shrink-0 accent-ink" disabled={!inStock(c)} checked={c.id === chosen?.id} onChange={() => setCategoryId(c.id)} />
                    <span className="min-w-0 flex-1">
                      <span className="block font-bold">{c.name}</span>
                      <span className="num text-sm">{!inStock(c) ? "Sold out" : c.available <= 20 ? `Only ${c.available} left` : `${c.available.toLocaleString("en-GB")} left`}</span>
                    </span>
                    <span className="num text-right">
                      {user && !user.organizer
                        ? <><span className="block text-lg font-bold">{money(c.memberPrice)}</span><s className="text-sm"><span className="sr-only">instead of </span>{money(c.price)}</s></>
                        : <span className="text-lg font-bold">{money(c.price)}</span>}
                    </span>
                  </label>
                ))}
              </div>
            </fieldset>
          )}
          {chosen && !salesNote(date) && (
            <div className="flex items-center gap-4">
              <span id="quantity" className="mr-2 font-semibold">How many?</span>
              <button type="button" className={step} aria-label="One ticket less" disabled={count <= 1} onClick={() => setQuantity(count - 1)}><Minus className="size-5" aria-hidden /></button>
              <output aria-labelledby="quantity" className="num w-8 text-center text-2xl font-bold">{count}</output>
              <button type="button" className={step} aria-label="One ticket more" disabled={count >= limit} onClick={() => setQuantity(count + 1)}><Plus className="size-5" aria-hidden /></button>
              {count >= 10 && <span className="text-sm">10 is the most per booking.</span>}
            </div>
          )}
        </div>
      </Ticket>
    </section>
  );
}

function Reviews({ event }: { event: EventDetail }) {
  const { data, error, hasNextPage, fetchNextPage, isFetchingNextPage, refetch } = useInfiniteQuery({
    queryKey: ["reviews", event.id],
    queryFn: ({ pageParam }) => api.reviews(event.id, pageParam),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.nextCursor ?? undefined,
  });
  const reviews = data?.pages.flatMap((p) => p.items);

  return (
    <section className="page grid gap-x-14 gap-y-10 pt-24 lg:grid-cols-[1fr_24rem]">
      <div>
        <h2 className="display text-3xl sm:text-4xl">Reviews</h2>
        {error && <div className="mt-6"><Alert title="Reviews did not load"><button type="button" className="font-semibold underline" onClick={() => refetch()}>Try again</button></Alert></div>}
        {!reviews && !error && <Skeleton className="mt-6 h-40" />}
        {reviews?.length === 0 && <p className="mt-4 text-lg text-ink-soft">Nobody has reviewed this event yet. You can, once you have been there.</p>}
        <ul className="mt-4 divide-y divide-line">
          {reviews?.map((r) => (
            <li key={r.id} className="py-6">
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                <b>{r.author}</b><Stars value={r.rating} /><span className="text-sm text-ink-soft">{shortDate(r.createdAt)}</span>
              </div>
              <p className="mt-2 max-w-[65ch] leading-relaxed whitespace-pre-line wrap-anywhere">{r.comment}</p>
            </li>
          ))}
        </ul>
        {hasNextPage && <Button kind="outline" className="mt-4" busy={isFetchingNextPage} onClick={() => fetchNextPage()}>Show more reviews</Button>}
      </div>
      <WriteReview event={event} />
    </section>
  );
}

function WriteReview({ event }: { event: EventDetail }) {
  const { user } = useAuth();
  const cache = useQueryClient();
  const [rating, setRating] = useState(0);
  const [author, setAuthor] = useState(user?.name ?? "");
  const [comment, setComment] = useState("");
  const [tried, setTried] = useState(false);
  const save = useMutation({
    mutationFn: () => api.addReview(event.id, { author: author.trim(), rating, comment: comment.trim() }),
    onSuccess: () => {
      cache.invalidateQueries({ queryKey: ["reviews", event.id] });
      // The average is recalculated in the background a moment later.
      setTimeout(() => cache.invalidateQueries({ queryKey: ["event", event.id] }), 3000);
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setTried(true);
    if (rating && author.trim() && comment.trim()) save.mutate();
  };

  if (user?.organizer) return null;
  if (!user) {
    return (
      <aside className="self-start rounded-sm bg-wash p-6">
        <h3 className="text-xl font-bold">Were you there?</h3>
        <p className="mt-2 text-ink-soft">People who attended can rate this event.</p>
        <Link to={`/sign-in?next=/events/${event.id}`} className="mt-4 inline-flex min-h-11 items-center font-semibold underline decoration-2 underline-offset-4">Sign in to write a review</Link>
      </aside>
    );
  }
  if (save.isSuccess) return <aside className="self-start"><Alert kind="success" title="Thank you for your review">It is published below the event.</Alert></aside>;

  return (
    <form onSubmit={submit} noValidate className="space-y-5 self-start rounded-sm bg-wash p-6">
      <div>
        <h3 className="text-xl font-bold">Were you there?</h3>
        <p className="mt-1 text-ink-soft">You can write one review after you have attended.</p>
      </div>
      <fieldset>
        <legend className="mb-1.5 text-sm font-semibold">Your rating</legend>
        <div className="flex gap-1.5">
          {[1, 2, 3, 4, 5].map((n) => (
            <label key={n} className={`num inline-flex size-12 cursor-pointer items-center justify-center rounded-md text-lg font-bold transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-green ${n <= rating ? "bg-ink text-white" : "bg-white ring-1 ring-ink/45 ring-inset hover:bg-pink"}`}>
              <input type="radio" name="rating" className="sr-only" checked={rating === n} onChange={() => setRating(n)} aria-label={`${n} out of 5`} />{n}
            </label>
          ))}
        </div>
        {tried && !rating && <p className="mt-1.5 text-sm font-medium text-error">Choose a rating from 1 to 5.</p>}
      </fieldset>
      <Field label="Name shown with your review" error={tried && !author.trim() ? "Enter a name." : undefined}>
        {(p) => <input {...p} maxLength={40} value={author} onChange={(e) => setAuthor(e.target.value)} />}
      </Field>
      <Field label="Your review" error={tried && !comment.trim() ? "Write a few words about the event." : undefined}>
        {(p) => <textarea {...p} rows={4} maxLength={2000} value={comment} onChange={(e) => setComment(e.target.value)} className={p.className + " py-2.5"} />}
      </Field>
      {save.error && <Alert>{errorText(save.error)}</Alert>}
      <Button type="submit" busy={save.isPending}>Publish review</Button>
    </form>
  );
}
