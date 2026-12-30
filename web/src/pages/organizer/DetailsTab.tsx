import { useMutation } from "@tanstack/react-query";
import { ImageUp } from "lucide-react";
import { type ChangeEvent, useRef, useState } from "react";
import { Poster } from "../../components/Poster";
import { Alert, Button, errorText } from "../../components/ui";
import { api } from "../../lib/api";
import { EventForm } from "./EventForm";
import { useEventSaved, useManagedEvent } from "./ManageEvent";

const MAX_BYTES = 5 * 1024 * 1024;

export function DetailsTab() {
  const event = useManagedEvent();
  const saved = useEventSaved();
  const save = useMutation({ mutationFn: (v: Parameters<typeof api.updateEvent>[1]) => api.updateEvent(event.id, v), onSuccess: saved });
  const { name, category, venue, city, description } = event;
  return (
    <div className="grid gap-x-16 gap-y-12 lg:grid-cols-[1fr_20rem]">
      <EventForm initial={{ name, category, venue, city, description }} action="Save changes" busy={save.isPending} error={save.error}
        saved={save.isSuccess} onSave={(v) => save.mutate(v)} />
      <PosterUpload />
    </div>
  );
}

function PosterUpload() {
  const event = useManagedEvent();
  const saved = useEventSaved();
  const input = useRef<HTMLInputElement>(null);
  const [wrong, setWrong] = useState("");
  const upload = useMutation({ mutationFn: (file: File) => api.uploadPoster(event.id, file), onSuccess: saved });
  const choose = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    const bad = !["image/jpeg", "image/png", "image/webp"].includes(file.type) || file.size > MAX_BYTES;
    setWrong(bad ? "Use a JPEG, PNG or WebP file up to 5 MB." : "");
    if (!bad) upload.mutate(file);
  };
  return (
    <section aria-label="Poster" className="space-y-4 max-lg:max-w-xs">
      <Poster event={event} className={`rounded-sm transition-opacity ${upload.isPending ? "opacity-50" : ""}`} />
      <input ref={input} type="file" accept="image/jpeg,image/png,image/webp" onChange={choose} className="hidden" aria-label="Poster image" />
      <Button kind="outline" className="w-full" busy={upload.isPending} onClick={() => input.current?.click()}>
        {!upload.isPending && <ImageUp className="size-5" aria-hidden />}{upload.isPending ? "Uploading" : event.posterUrl ? "Replace poster" : "Upload poster"}
      </Button>
      {wrong || upload.error ? <Alert>{wrong || errorText(upload.error)}</Alert>
        : upload.isSuccess ? <Alert kind="success">The new poster is live.</Alert>
        : <p className="text-sm text-ink-soft">JPEG, PNG or WebP, up to 5 MB. Upright 4:5 images fit best.</p>}
    </section>
  );
}
