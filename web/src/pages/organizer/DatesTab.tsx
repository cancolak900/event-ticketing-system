import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Alert, Button, Empty, errorText, Field, LoadError, Skeleton } from "../../components/ui";
import { api, type CategoryInput, type OccurrenceInput } from "../../lib/api";
import { dateTime, fromLocalInput, money, parseMoney, plural, toLocalInput } from "../../lib/format";
import type { Occurrence, TicketCategory } from "../../lib/types";
import { useManagedEvent } from "./ManageEvent";

export function DatesTab() {
  const event = useManagedEvent();
  const cache = useQueryClient();
  const { data, error, refetch } = useQuery({ queryKey: ["my-dates", event.id], queryFn: () => api.myOccurrences(event.id) });
  const [adding, setAdding] = useState(false);
  const refresh = () => {
    cache.invalidateQueries({ queryKey: ["my-dates", event.id] });
    cache.invalidateQueries({ queryKey: ["availability", event.id] });
  };
  if (error) return <LoadError error={error} retry={refetch} />;
  if (!data) return <Skeleton className="h-64" />;
  return (
    <div className="space-y-10">
      {data.length === 0 && !adding && <Empty title="No dates yet">Add the first date with its ticket types and prices.</Empty>}
      {data.map((o) => <DateCard key={o.id} occurrence={o} onChange={refresh} />)}
      {adding ? <NewDate eventId={event.id} onDone={() => { setAdding(false); refresh(); }} onCancel={() => setAdding(false)} />
        : <Button onClick={() => setAdding(true)}><Plus className="size-5" aria-hidden />Add a date</Button>}
    </div>
  );
}

interface Times { starts: string; opens: string; closes: string }

function timesProblem(t: Times): string | null {
  if (!t.starts || !t.opens || !t.closes) return "Fill in all three dates.";
  if (t.opens >= t.closes) return "Sales must open before they close.";
  if (t.closes > t.starts) return "Sales must close no later than the start.";
  return null;
}
const toInput = (t: Times): OccurrenceInput => ({ startsAt: fromLocalInput(t.starts), salesOpenAt: fromLocalInput(t.opens), salesCloseAt: fromLocalInput(t.closes) });

function TimeFields({ value, onChange }: { value: Times; onChange: (t: Times) => void }) {
  const field = (label: string, key: keyof Times) => (
    <Field label={label}>{(p) => <input {...p} type="datetime-local" value={value[key]} onChange={(e) => onChange({ ...value, [key]: e.target.value })} />}</Field>
  );
  return <div className="grid gap-5 sm:grid-cols-3">{field("Starts", "starts")}{field("Sales open", "opens")}{field("Sales close", "closes")}</div>;
}

function DateCard({ occurrence: o, onChange }: { occurrence: Occurrence; onChange: () => void }) {
  const past = +new Date(o.startsAt) <= Date.now();
  const [open, setOpen] = useState<string | null>(null); // "times", "new" or a category id
  const [times, setTimes] = useState<Times>({ starts: toLocalInput(o.startsAt), opens: toLocalInput(o.salesOpenAt), closes: toLocalInput(o.salesCloseAt) });
  const [wrong, setWrong] = useState<string | null>(null);
  const done = () => { setOpen(null); onChange(); };
  const move = useMutation({ mutationFn: () => api.updateOccurrence(o.id, toInput(times)), onSuccess: done });
  const submit = (e: FormEvent) => { e.preventDefault(); const p = timesProblem(times); setWrong(p); if (!p) move.mutate(); };

  return (
    <section className="border-t-2 border-ink pt-5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-8 gap-y-2">
        <h2 className="num text-2xl font-bold">{dateTime(o.startsAt)}</h2>
        {past ? <span className="text-ink-soft">This date has passed</span>
          : open !== "times" && <Button kind="quiet" onClick={() => setOpen("times")}>Change date or sales</Button>}
      </div>
      {open === "times" ? (
        <form onSubmit={submit} className="mt-4 space-y-5 rounded-sm bg-wash p-5">
          <TimeFields value={times} onChange={setTimes} />
          <p className="text-sm text-ink-soft">Times are in Istanbul time. Everyone with a booking is told about a new start.</p>
          {(wrong || move.error) && <Alert>{wrong ?? errorText(move.error)}</Alert>}
          <div className="flex gap-3"><Button type="submit" busy={move.isPending}>Save dates</Button><Button kind="quiet" onClick={() => setOpen(null)}>Close</Button></div>
        </form>
      ) : <p className="num text-ink-soft">On sale from {dateTime(o.salesOpenAt)} to {dateTime(o.salesCloseAt)}</p>}

      <ul className="mt-4 divide-y divide-line">
        {o.categories.map((c) => open === c.id
          ? <li key={c.id} className="py-4"><CategoryForm category={c} onDone={done} onCancel={() => setOpen(null)} save={(v) => api.updateCategory(c.id, v)} /></li>
          : <CategoryRow key={c.id} category={c} onEdit={past ? undefined : () => setOpen(c.id)} />)}
      </ul>
      {!past && (open === "new"
        ? <div className="mt-3"><CategoryForm onDone={done} onCancel={() => setOpen(null)} save={(v) => api.addCategory(o.id, v)} /></div>
        : <Button kind="quiet" className="mt-2" onClick={() => setOpen("new")}><Plus className="size-5" aria-hidden />Add a ticket type</Button>)}
    </section>
  );
}

function CategoryRow({ category: c, onEdit }: { category: TicketCategory; onEdit?: () => void }) {
  const sold = c.capacity - c.available;
  return (
    <li className="num grid grid-cols-[1fr_auto] items-center gap-x-6 gap-y-2 py-3 sm:grid-cols-[1.2fr_7rem_1.4fr_4rem]">
      <b>{c.name}</b>
      <span className="text-right">{money(c.price)}</span>
      <span className="max-sm:col-span-2">
        <span className="flex justify-between text-sm"><span>{sold.toLocaleString("en-GB")} of {c.capacity.toLocaleString("en-GB")} sold</span><span>{c.available === 0 ? "Sold out" : `${c.available.toLocaleString("en-GB")} left`}</span></span>
        <span aria-hidden className="mt-1.5 block h-2 overflow-hidden bg-line"><span className="block h-full bg-green" style={{ width: `${(sold / c.capacity) * 100}%` }} /></span>
      </span>
      {onEdit && <Button kind="quiet" className="max-sm:justify-self-start" onClick={onEdit} aria-label={`Edit ${c.name}`}>Edit</Button>}
    </li>
  );
}

interface Draft { name: string; price: string; capacity: string }
const emptyDraft: Draft = { name: "", price: "", capacity: "" };

function readDraft(d: Draft): CategoryInput | string {
  const price = parseMoney(d.price);
  const capacity = /^\d+$/.test(d.capacity.trim()) ? Number(d.capacity) : 0;
  if (!d.name.trim()) return "Give every ticket type a name.";
  if (price === null) return "Enter the price as an amount such as 450.";
  if (capacity < 1) return "Enter how many tickets there are, 1 or more.";
  return { name: d.name.trim(), price, capacity };
}

function DraftFields({ value, onChange }: { value: Draft; onChange: (d: Draft) => void }) {
  const set = (key: keyof Draft) => (e: { target: { value: string } }) => onChange({ ...value, [key]: e.target.value });
  return (
    <div className="grid flex-1 gap-4 sm:grid-cols-[1.6fr_1fr_1fr]">
      <Field label="Ticket type">{(p) => <input {...p} maxLength={80} placeholder="General admission" value={value.name} onChange={set("name")} />}</Field>
      <Field label="Price (₺)">{(p) => <input {...p} inputMode="decimal" value={value.price} onChange={set("price")} />}</Field>
      <Field label="Capacity">{(p) => <input {...p} inputMode="numeric" value={value.capacity} onChange={set("capacity")} />}</Field>
    </div>
  );
}

function CategoryForm({ category: c, save, onDone, onCancel }: {
  category?: TicketCategory; save: (v: CategoryInput) => Promise<unknown>; onDone: () => void; onCancel: () => void;
}) {
  const [draft, setDraft] = useState<Draft>(c ? { name: c.name, price: String(c.price / 100), capacity: String(c.capacity) } : emptyDraft);
  const [wrong, setWrong] = useState("");
  const send = useMutation({ mutationFn: save, onSuccess: onDone });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const read = readDraft(draft);
    setWrong(typeof read === "string" ? read : "");
    if (typeof read !== "string") send.mutate(read);
  };
  return (
    <form onSubmit={submit} className="space-y-5 rounded-sm bg-wash p-5">
      <DraftFields value={draft} onChange={setDraft} />
      {c && <p className="num text-sm text-ink-soft">{plural(c.capacity - c.available, "ticket")} sold. A new price applies to new bookings only.</p>}
      {(wrong || send.error) && <Alert>{wrong || errorText(send.error)}</Alert>}
      <div className="flex gap-3"><Button type="submit" busy={send.isPending}>{c ? "Save ticket type" : "Add ticket type"}</Button><Button kind="quiet" onClick={onCancel}>Close</Button></div>
    </form>
  );
}

function NewDate({ eventId, onDone, onCancel }: { eventId: string; onDone: () => void; onCancel: () => void }) {
  const [times, setTimes] = useState<Times>({ starts: "", opens: toLocalInput(new Date().toISOString()), closes: "" });
  const [drafts, setDrafts] = useState([emptyDraft]);
  const [wrong, setWrong] = useState("");
  const add = useMutation({ mutationFn: (body: Parameters<typeof api.addOccurrence>[1]) => api.addOccurrence(eventId, body), onSuccess: onDone });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const read = drafts.map(readDraft);
    const problem = timesProblem(times) ?? read.find((r) => typeof r === "string");
    setWrong((problem as string) ?? "");
    if (!problem) add.mutate({ ...toInput(times), categories: read as CategoryInput[] });
  };
  // Sales normally stop when the event starts, so that is filled in until it is changed.
  const change = (t: Times) => setTimes(t.starts !== times.starts && (!times.closes || times.closes === times.starts) ? { ...t, closes: t.starts } : t);
  return (
    <form onSubmit={submit} className="space-y-6 border-t-2 border-ink pt-5">
      <h2 className="text-2xl font-bold">New date</h2>
      <TimeFields value={times} onChange={change} />
      <p className="text-sm text-ink-soft">Times are in Istanbul time.</p>
      {drafts.map((d, i) => (
        <div key={i} className="flex items-end gap-2">
          <DraftFields value={d} onChange={(next) => setDrafts(drafts.map((old, j) => (j === i ? next : old)))} />
          {drafts.length > 1 && <button type="button" aria-label="Remove ticket type" className="inline-flex size-12 items-center justify-center rounded-md hover:bg-wash" onClick={() => setDrafts(drafts.filter((_, j) => j !== i))}><Trash2 className="size-5" aria-hidden /></button>}
        </div>
      ))}
      <Button kind="quiet" onClick={() => setDrafts([...drafts, emptyDraft])}><Plus className="size-5" aria-hidden />Another ticket type</Button>
      {(wrong || add.error) && <Alert>{wrong || errorText(add.error)}</Alert>}
      <div className="flex gap-3"><Button type="submit" busy={add.isPending}>Add date</Button><Button kind="quiet" onClick={onCancel}>Close</Button></div>
    </form>
  );
}
