import { useInfiniteQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Link } from "react-router";
import { Poster } from "../../components/Poster";
import { Button, ButtonLink, Empty, LoadError, Rating, Skeleton, useTitle } from "../../components/ui";
import { api } from "../../lib/api";
import { CATEGORIES } from "../../lib/categories";
import type { EventStatus } from "../../lib/types";

export function Status({ value }: { value: EventStatus }) {
  const [text, colour] = {
    DRAFT: ["Draft", "bg-line text-ink"], PUBLISHED: ["On sale", "bg-green text-white"], ARCHIVED: ["Archived", "bg-ink-soft text-white"],
  }[value];
  return <span className={`inline-block rounded-sm px-2.5 py-1 text-sm font-semibold ${colour}`}>{text}</span>;
}

export function MyEventsPage() {
  useTitle("My events");
  const { data, error, refetch, hasNextPage, fetchNextPage, isFetchingNextPage } = useInfiniteQuery({
    queryKey: ["my-events"],
    queryFn: ({ pageParam }) => api.myEvents(pageParam),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.nextCursor ?? undefined,
  });
  const events = data?.pages.flatMap((p) => p.items);
  return (
    <div className="page pt-12">
      <div className="flex flex-wrap items-center justify-between gap-5">
        <h1 className="display text-4xl sm:text-5xl">My events</h1>
        <ButtonLink to="/organizer/events/new"><Plus className="size-5" aria-hidden />New event</ButtonLink>
      </div>
      {error && !events ? <LoadError error={error} retry={refetch} />
        : !events ? <div className="mt-8 space-y-3">{[1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-24" />)}</div>
        : events.length === 0 ? <Empty title="Nothing on the bill yet">Create an event, add its dates and tickets, then publish it.</Empty>
        : (
          <ul className="mt-8 divide-y divide-line border-y border-line">
            {events.map((e) => (
              <li key={e.id}>
                <Link to={`/organizer/events/${e.id}`} className="group grid grid-cols-[4rem_1fr_auto] items-center gap-x-5 py-4 transition-colors hover:bg-wash sm:grid-cols-[4rem_1fr_7rem_10rem_6rem]">
                  <Poster event={e} className="[&_span]:hidden" />
                  <span className="min-w-0"><b className="block text-lg underline-offset-4 group-hover:underline">{e.name}</b><span className="text-ink-soft">{e.venue}, {e.city}</span></span>
                  <span className="max-sm:hidden">{CATEGORIES[e.category].one}</span>
                  <span className="max-sm:hidden"><Rating value={e.rating} count={e.reviewCount} className="text-sm" /></span>
                  <span className="text-right"><Status value={e.status} /></span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      {hasNextPage && <Button kind="outline" className="mt-8" busy={isFetchingNextPage} onClick={() => fetchNextPage()}>Show more</Button>}
    </div>
  );
}
