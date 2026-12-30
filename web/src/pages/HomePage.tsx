import { useQuery } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { type CSSProperties, useState } from "react";
import { Link, useNavigate } from "react-router";
import { Guilloche } from "../components/Guilloche";
import { Poster } from "../components/Poster";
import { basicsQuery, SearchTicket } from "../components/SearchTicket";
import { LoadError, Rating, Skeleton, useTitle } from "../components/ui";
import { api } from "../lib/api";
import { CATEGORIES } from "../lib/categories";
import { day, money, month, time, weekday } from "../lib/format";
import type { Category, EventSummary } from "../lib/types";

export function HomePage() {
  useTitle("");
  const navigate = useNavigate();
  const { data, error, refetch } = useQuery({
    queryKey: ["search", "home"],
    queryFn: () => api.searchEvents({ sort: "date", pageSize: 12 }),
  });

  return (
    <>
      <section className="relative overflow-hidden bg-pink">
        <Guilloche seed="gise" className="-top-48 -right-40 w-[46rem] text-ink opacity-15" />
        <div className="page relative pt-8 pb-10 sm:pt-12">
          <h1 className="display max-w-[15ch] text-[clamp(2.5rem,6.6vw,5.5rem)]">Find the night. Keep the stub.</h1>
          <div className="mt-8 sm:mt-10">
            <SearchTicket initial={{ q: "", dateFrom: "", dateTo: "", quantity: "1" }}
              onSearch={(v) => navigate(`/events?${basicsQuery(v)}`)} />
          </div>
        </div>
        {!error && data?.items.length !== 0 && <PosterWall events={data?.items} />}
      </section>

      <div className="page">
        {error ? <LoadError error={error} retry={refetch} /> : data?.items.length !== 0 && <Listing events={data?.items} />}
        <Papers />
      </div>
    </>
  );
}

/** Posters side by side without gaps, the way they are pasted on a street wall. */
function PosterWall({ events }: { events?: EventSummary[] }) {
  const [leaving, setLeaving] = useState<string>();
  return (
    <div role="list" aria-label="Coming up next"
      className="poster-wall relative flex snap-x overflow-x-auto [scrollbar-color:var(--color-ink)_transparent] [scrollbar-width:thin]">
      {(events ?? Array.from({ length: 6 }, () => null)).map((event, i) => (
        <div key={event?.id ?? i} role="listitem" style={{ "--i": Math.min(i, 6) } as CSSProperties}
          className="w-[62vw] shrink-0 snap-start sm:w-[34vw] lg:w-[21.5vw]">
          {event ? (
            <Link to={`/events/${event.id}`} viewTransition onClick={() => setLeaving(event.id)}
              className="group relative block overflow-hidden focus-visible:-outline-offset-8 focus-visible:outline-white">
              <Poster event={event} eager={i < 6} shared={leaving === event.id} />
              <span className="absolute inset-x-0 bottom-0 flex translate-y-full items-center justify-between gap-3 bg-ink px-4 py-3 text-white transition-transform duration-200 group-hover:translate-y-0 group-focus-visible:translate-y-0">
                <span className="truncate font-semibold">{event.name}</span>
                <span className="num shrink-0">{money(event.price)}</span>
              </span>
            </Link>
          ) : <Skeleton className="aspect-[4/5] rounded-none bg-ink/10" />}
        </div>
      ))}
    </div>
  );
}

function Listing({ events }: { events?: EventSummary[] }) {
  return (
    <section className="pt-20">
      <div className="flex flex-wrap items-end justify-between gap-4 pb-6">
        <h2 className="display text-4xl sm:text-5xl">Coming up</h2>
        <Link to="/events" className="inline-flex min-h-11 items-center gap-2 font-semibold underline decoration-2 underline-offset-4">
          See all events<ArrowRight className="size-5" aria-hidden />
        </Link>
      </div>
      <ol className="border-t-2 border-ink">
        {events ? events.slice(0, 7).map((event) => (
          <li key={event.id} className="border-b border-line">
            <Link to={`/events/${event.id}`}
              className="group grid grid-cols-[4.5rem_1fr_auto] items-center gap-x-5 gap-y-1 py-4 transition-colors hover:bg-wash sm:grid-cols-[9rem_1.4fr_1fr_auto_7rem] sm:gap-x-8">
              <span className="num flex items-center gap-3 max-sm:flex-col max-sm:items-start max-sm:gap-0">
                <span className="display text-4xl">{day(event.startsAt)}</span>
                <span className="text-sm font-semibold">{month(event.startsAt)}<span className="max-sm:hidden"><br />{weekday(event.startsAt)} {time(event.startsAt)}</span></span>
              </span>
              <span className="min-w-0">
                <span className="block text-xl leading-tight font-bold underline-offset-4 group-hover:underline sm:text-2xl">{event.name}</span>
                <span className="mt-1 block text-ink-soft sm:hidden">{event.venue}, {event.city}</span>
              </span>
              <span className="text-ink-soft max-sm:hidden">{event.venue}<br />{event.city}</span>
              <span className="max-sm:hidden"><Rating value={event.rating} count={event.reviewCount} className="text-sm" /></span>
              <span className="num text-right text-lg font-semibold">{money(event.price)}</span>
            </Link>
          </li>
        )) : Array.from({ length: 5 }, (_, i) => <li key={i} className="border-b border-line py-4"><Skeleton className="h-12" /></li>)}
      </ol>
    </section>
  );
}

function Papers() {
  return (
    <nav aria-label="Categories" className="grid gap-4 pt-20 md:grid-cols-[1.35fr_1fr_1fr]">
      {(Object.keys(CATEGORIES) as Category[]).map((key) => (
        <Link key={key} to={`/events?category=${key}`}
          className={`group relative flex min-h-44 items-end justify-between overflow-hidden rounded-sm p-6 md:min-h-72 ${CATEGORIES[key].paper}`}>
          <Guilloche seed={key} className="-top-1/3 -right-1/4 w-96 opacity-45 transition-transform duration-700 ease-out group-hover:rotate-12 motion-reduce:transform-none" />
          <span className="display relative text-4xl md:text-3xl lg:text-4xl xl:text-[2.75rem]">{CATEGORIES[key].many}</span>
          <ArrowRight className="relative size-9 shrink-0" aria-hidden />
        </Link>
      ))}
    </nav>
  );
}
