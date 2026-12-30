import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { useTitle } from "../../components/ui";
import { api } from "../../lib/api";
import { EventForm } from "./EventForm";

export function NewEventPage() {
  useTitle("New event");
  const navigate = useNavigate();
  const cache = useQueryClient();
  const create = useMutation({
    mutationFn: api.createEvent,
    onSuccess: (event) => {
      cache.invalidateQueries({ queryKey: ["my-events"] });
      navigate(`/organizer/events/${event.id}/dates`);
    },
  });
  return (
    <div className="page pt-12">
      <h1 className="display text-4xl sm:text-5xl">New event</h1>
      <p className="mt-4 mb-9 text-lg text-ink-soft">Nobody sees it until you publish it.</p>
      <EventForm action="Create draft" busy={create.isPending} error={create.error} onSave={(v) => create.mutate(v)} />
    </div>
  );
}
