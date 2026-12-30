import { Search } from "lucide-react";
import { type FormEvent, useId, useState } from "react";
import { Guilloche } from "./Guilloche";

export interface Basics { q: string; dateFrom: string; dateTo: string; quantity: string }

/** The search form is a blank ticket: fill in what, when and how many. */
export function SearchTicket({ initial, onSearch }: { initial: Basics; onSearch: (values: Basics) => void }) {
  const [values, setValues] = useState(initial);
  const id = useId();
  const set = (key: keyof Basics) => (e: { target: { value: string } }) => setValues((v) => ({ ...v, [key]: e.target.value }));
  const submit = (e: FormEvent) => { e.preventDefault(); onSearch(values); };
  const blank = "h-12 w-full border-b-2 border-ink bg-transparent transition-shadow [--focus-shadow:0_2px_0_var(--color-green)] text-base font-medium sm:text-lg placeholder:font-normal placeholder:text-ink-soft";
  const label = "block text-sm font-semibold";

  return (
    <form role="search" onSubmit={submit} className="ticket drop-shadow-[0_14px_20px_rgb(43_10_26/0.16)]">
      <div className="ticket-main overflow-hidden bg-white">
        <Guilloche seed="search" className="-top-24 -left-28 w-72 text-pink opacity-70" />
        <div className="relative grid grid-cols-2 gap-x-5 gap-y-5 p-5 sm:p-8 lg:gap-x-7 lg:grid-cols-[1.7fr_1fr_1fr_0.6fr]">
          <div className="col-span-2 lg:col-span-1">
            <label htmlFor={id + "q"} className={label}>Event, venue or city</label>
            <input id={id + "q"} type="search" maxLength={200} placeholder="Try jazz in Istanbul" value={values.q} onChange={set("q")} className={blank} />
          </div>
          <div>
            <label htmlFor={id + "from"} className={label}>From</label>
            <input id={id + "from"} type="date" value={values.dateFrom} max={values.dateTo || undefined} onChange={set("dateFrom")} className={blank} />
          </div>
          <div>
            <label htmlFor={id + "to"} className={label}>To</label>
            <input id={id + "to"} type="date" value={values.dateTo} min={values.dateFrom || undefined} onChange={set("dateTo")} className={blank} />
          </div>
          <div className="col-span-2 lg:col-span-1">
            <label htmlFor={id + "n"} className={label}>Tickets</label>
            <select id={id + "n"} value={values.quantity} onChange={set("quantity")} className={blank + " num"}>
              {Array.from({ length: 10 }, (_, i) => <option key={i}>{i + 1}</option>)}
            </select>
          </div>
        </div>
      </div>
      <div className="ticket-stub bg-green text-white md:w-48">
        <button className="flex min-h-16 w-full items-center justify-center gap-3 px-6 text-lg font-bold transition-colors hover:bg-green-dark focus-visible:-outline-offset-8 focus-visible:outline-white md:h-full">
          <Search className="size-6" aria-hidden />Search
        </button>
      </div>
    </form>
  );
}

export function basicsQuery(values: Basics): URLSearchParams {
  const params = new URLSearchParams();
  if (values.q.trim()) params.set("q", values.q.trim());
  if (values.dateFrom) params.set("dateFrom", values.dateFrom);
  if (values.dateTo) params.set("dateTo", values.dateTo);
  if (values.quantity !== "1") params.set("quantity", values.quantity);
  return params;
}
