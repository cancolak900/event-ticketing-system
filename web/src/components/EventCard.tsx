import { useState } from "react";
import { Link } from "react-router";
import { money, shortDate } from "../lib/format";
import type { EventSummary } from "../lib/types";
import { Poster } from "./Poster";
import { Rating, Skeleton } from "./ui";

export function EventCard({ event, eager }: { event: EventSummary; eager?: boolean }) {
  // Only the clicked card may carry the shared name, otherwise the browser skips the transition.
  const [leaving, setLeaving] = useState(false);
  return (
    <Link to={`/events/${event.id}`} viewTransition onClick={() => setLeaving(true)} className="group block">
      <div className="overflow-hidden rounded-sm">
        <Poster event={event} eager={eager} shared={leaving}
          className="transition-transform duration-500 ease-out group-hover:scale-[1.035] motion-reduce:transform-none" />
      </div>
      <h3 className="mt-4 text-xl leading-tight font-bold decoration-2 underline-offset-4 group-hover:underline">{event.name}</h3>
      <p className="mt-1 text-ink-soft">{shortDate(event.startsAt)}, {event.venue}, {event.city}</p>
      <div className="mt-2 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <span className="num font-semibold">from {money(event.price)}</span>
        <Rating value={event.rating} count={event.reviewCount} className="text-sm" />
      </div>
    </Link>
  );
}

export const cardGrid = "grid grid-cols-2 gap-x-5 gap-y-10 sm:gap-x-7 lg:grid-cols-4 lg:gap-y-14";

export const CardSkeleton = () => (
  <div>
    <Skeleton className="aspect-[4/5]" />
    <Skeleton className="mt-4 h-6 w-3/4" />
    <Skeleton className="mt-2 h-5 w-1/2" />
  </div>
);
