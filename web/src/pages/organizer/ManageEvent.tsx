import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Outlet, useOutletContext, useParams } from "react-router";
import { Alert, Button, ButtonLink, Empty, errorText, LoadError, Skeleton, useTitle } from "../../components/ui";
import { api, ApiError } from "../../lib/api";
import type { EventDetail } from "../../lib/types";
import { Status } from "./MyEventsPage";

export const useManagedEvent = () => useOutletContext<EventDetail>();

/** Puts a changed event into every place that shows it. */
export function useEventSaved() {
  const cache = useQueryClient();
  return (event: EventDetail) => {
    cache.setQueryData(["my-event", event.id], event);
    cache.invalidateQueries({ queryKey: ["my-events"] });
    cache.invalidateQueries({ queryKey: ["event", event.id] });
    cache.invalidateQueries({ queryKey: ["search"] });
  };
}

export function ManageEvent() {
  const { id = "" } = useParams();
  const { data: event, error, refetch } = useQuery({ queryKey: ["my-event", id], queryFn: () => api.myEvent(id) });
  const dates = useQuery({ queryKey: ["my-dates", id], queryFn: () => api.myOccurrences(id), enabled: !!event });
  const saved = useEventSaved();
  const [archiving, setArchiving] = useState(false);
  const status = useMutation({
    mutationFn: (next: "PUBLISHED" | "ARCHIVED") => api.updateEvent(id, { status: next }),
    onSuccess: (e) => { saved(e); setArchiving(false); },
  });
  useTitle(event?.name ?? "Event");

  if (error instanceof ApiError && [403, 404].includes(error.status)) {
    return (
      <div className="page">
        <Empty title={error.status === 403 ? "Not your event" : "Event not found"} action={<ButtonLink to="/organizer">My events</ButtonLink>}>
          {error.status === 403 ? "This event belongs to another organizer. Only its owner can see or change it." : error.message}
        </Empty>
      </div>
    );
  }
  if (error) return <div className="page"><LoadError error={error} retry={refetch} /></div>;
  if (!event) return <div className="page pt-16"><Skeleton className="h-12 w-1/2" /><Skeleton className="mt-10 h-96" /></div>;

  const hasTickets = dates.data?.some((d) => d.categories.length > 0);
  const tab = ({ isActive }: { isActive: boolean }) =>
    `inline-flex min-h-12 shrink-0 items-center border-b-4 px-1 font-semibold ${isActive ? "border-ink" : "border-transparent text-ink-soft hover:text-ink"}`;
  return (
    <div className="page pt-8">
      <Link to="/organizer" className="inline-flex min-h-11 items-center gap-2 font-semibold underline-offset-4 hover:underline"><ArrowLeft className="size-5" aria-hidden />My events</Link>
      <div className="mt-3 flex flex-wrap items-start justify-between gap-6">
        <div>
          <h1 className="display text-3xl wrap-anywhere sm:text-5xl">{event.name}</h1>
          <p className="mt-4 flex items-center gap-4"><Status value={event.status} />
            {event.status === "PUBLISHED" && <Link to={`/events/${id}`} className="font-semibold underline decoration-2 underline-offset-4">View public page</Link>}</p>
        </div>
        {event.status === "DRAFT" && <Button busy={status.isPending} disabled={!hasTickets} onClick={() => status.mutate("PUBLISHED")}>Publish event</Button>}
        {event.status === "PUBLISHED" && !archiving && <Button kind="quiet" onClick={() => setArchiving(true)}>Take off sale</Button>}
      </div>
      {event.status === "DRAFT" && hasTickets === false && <div className="mt-6"><Alert kind="info">Add a date with tickets before you publish.</Alert></div>}
      {archiving && (
        <section className="mt-6 max-w-xl rounded-sm bg-wash p-6">
          <h2 className="text-xl font-bold">Take this event off sale?</h2>
          <p className="mt-2">It disappears from search. Existing bookings stay valid. An archived event cannot be published again.</p>
          <div className="mt-5 flex flex-wrap gap-3">
            <Button kind="danger" busy={status.isPending} onClick={() => status.mutate("ARCHIVED")}>Take off sale</Button>
            <Button kind="ink" onClick={() => setArchiving(false)}>Keep it on sale</Button>
          </div>
        </section>
      )}
      {status.error && <div className="mt-6"><Alert>{errorText(status.error)}</Alert></div>}
      <nav aria-label="Event sections" className="mt-9 mb-9 flex gap-8 overflow-x-auto border-b border-line">
        <NavLink to="details" className={tab}>Details and poster</NavLink>
        <NavLink to="dates" className={tab}>Dates and tickets</NavLink>
        <NavLink to="bookings" className={tab}>Bookings</NavLink>
      </nav>
      <Outlet context={event} />
    </div>
  );
}
