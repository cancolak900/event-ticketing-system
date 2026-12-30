import { type FormEvent, useState } from "react";
import { Alert, Button, errorText, Field, fieldErrors } from "../../components/ui";
import type { EventInput } from "../../lib/api";
import { CATEGORIES } from "../../lib/categories";
import type { Category } from "../../lib/types";

export function EventForm({ initial, action, busy, error, saved, onSave }: {
  initial?: EventInput; action: string; busy: boolean; error: unknown; saved?: boolean; onSave: (values: EventInput) => void;
}) {
  const [v, setV] = useState<EventInput>(initial ?? { name: "", category: "CONCERT", venue: "", city: "", description: "" });
  const [tried, setTried] = useState(false);
  const server = fieldErrors(error);
  const set = (key: keyof EventInput) => (e: { target: { value: string } }) => setV({ ...v, [key]: e.target.value });
  const need = (key: keyof EventInput, text: string) => server[key] ?? (tried && !v[key].trim() ? text : undefined);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setTried(true);
    if (v.name.trim() && v.venue.trim() && v.city.trim()) onSave(v);
  };
  return (
    <form onSubmit={submit} noValidate className="grid max-w-2xl gap-6 sm:grid-cols-2">
      <Field label="Event name" className="sm:col-span-2" error={need("name", "Enter the name of the event.")}>
        {(p) => <input {...p} maxLength={200} value={v.name} onChange={set("name")} />}
      </Field>
      <Field label="Category">
        {(p) => <select {...p} value={v.category} onChange={set("category")}>{(Object.keys(CATEGORIES) as Category[]).map((c) => <option key={c} value={c}>{CATEGORIES[c].one}</option>)}</select>}
      </Field>
      <span className="max-sm:hidden" />
      <Field label="Venue" error={need("venue", "Enter the venue.")}>{(p) => <input {...p} maxLength={120} value={v.venue} onChange={set("venue")} />}</Field>
      <Field label="City" error={need("city", "Enter the city.")}>{(p) => <input {...p} maxLength={120} value={v.city} onChange={set("city")} />}</Field>
      <Field label="Description" className="sm:col-span-2" error={server.description}>
        {(p) => <textarea {...p} rows={6} maxLength={5000} value={v.description} onChange={set("description")} className={p.className + " py-2.5 leading-relaxed"} />}
      </Field>
      <div className="space-y-4 sm:col-span-2">
        {!!error && <Alert>{errorText(error)}</Alert>}
        {saved && !error && <Alert kind="success">Saved. Visitors see the change right away.</Alert>}
        <Button type="submit" busy={busy}>{action}</Button>
      </div>
    </form>
  );
}
