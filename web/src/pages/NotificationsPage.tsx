import { useInfiniteQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { Button, Empty, LoadError, Skeleton, useTitle } from "../components/ui";
import { api } from "../lib/api";
import { dateTime } from "../lib/format";

export function NotificationsPage() {
  useTitle("Notifications");
  const { data, error, refetch, hasNextPage, fetchNextPage, isFetchingNextPage } = useInfiniteQuery({
    queryKey: ["notifications"],
    queryFn: ({ pageParam }) => api.notifications(pageParam),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.nextCursor ?? undefined,
    staleTime: 0,
  });
  const items = data?.pages.flatMap((p) => p.items);
  return (
    <div className="page max-w-4xl! pt-12">
      <h1 className="display text-4xl sm:text-6xl">Notifications</h1>
      {error && !items ? <LoadError error={error} retry={refetch} />
        : !items ? <div className="mt-10 space-y-4">{[1, 2, 3].map((i) => <Skeleton key={i} className="h-20" />)}</div>
        : items.length === 0 ? <Empty title="All quiet">Confirmations, date changes and reminders for your bookings appear here.</Empty>
        : (
          <ul className="mt-8 divide-y divide-line border-y border-line">
            {items.map((n) => (
              <li key={n.id}>
                <Link to={`/tickets/${n.reference}`} className="group grid gap-x-8 gap-y-1 py-5 transition-colors hover:bg-wash sm:grid-cols-[1fr_auto]">
                  <h2 className="text-lg font-bold underline-offset-4 group-hover:underline">{n.title}</h2>
                  <time dateTime={n.createdAt} className="num text-sm text-ink-soft">{dateTime(n.createdAt)}</time>
                  <p className="max-w-[65ch] sm:col-span-2">{n.text}</p>
                </Link>
              </li>
            ))}
          </ul>
        )}
      {hasNextPage && <Button kind="outline" className="mt-8" busy={isFetchingNextPage} onClick={() => fetchNextPage()}>Show older</Button>}
    </div>
  );
}
