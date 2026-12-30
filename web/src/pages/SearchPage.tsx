import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useSearchParams } from "react-router";
import { CardSkeleton, cardGrid, EventCard } from "../components/EventCard";
import { type Basics, basicsQuery, SearchTicket } from "../components/SearchTicket";
import { Button, Empty, errorText, Pager, useTitle } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { CATEGORIES } from "../lib/categories";
import { parseMoney, plural } from "../lib/format";
import type { Category } from "../lib/types";

const PAGE_SIZE = 12;
const SORTS = [["", "Best match"], ["date", "Date"], ["price", "Price, low to high"], ["-price", "Price, high to low"], ["-rating", "Rating"]];

export function SearchPage() {
  useTitle("Find events");
  const [params, setParams] = useSearchParams();
  const get = (key: string) => params.get(key) ?? "";
  const number = (key: string) => (params.has(key) ? Number(params.get(key)) || undefined : undefined);
  const basics: Basics = { q: get("q"), dateFrom: get("dateFrom"), dateTo: get("dateTo"), quantity: get("quantity") || "1" };
  const page = number("page") ?? 1;
  const quantity = number("quantity") ?? 1;

  const request = {
    q: get("q"), dateFrom: get("dateFrom"), dateTo: get("dateTo"), quantity, category: get("category"),
    minPrice: number("minPrice"), maxPrice: number("maxPrice"), minRating: number("minRating"),
    sort: get("sort"), page, pageSize: PAGE_SIZE,
  };
  const { data, error, refetch, isPlaceholderData } = useQuery({
    queryKey: ["search", request],
    queryFn: () => api.searchEvents(request),
    placeholderData: keepPreviousData,
  });

  /** Changes filters and goes back to the first page. */
  const change = (values: Record<string, string>) => setParams((old) => {
    const next = new URLSearchParams(old);
    next.delete("page");
    for (const [key, value] of Object.entries(values)) if (value) next.set(key, value); else next.delete(key);
    return next;
  });
  const searchBasics = (values: Basics) => {
    const wanted = basicsQuery(values);
    change(Object.fromEntries(["q", "dateFrom", "dateTo", "quantity"].map((k) => [k, wanted.get(k) ?? ""])));
  };
  const filtered = [...params.keys()].some((k) => k !== "page" && k !== "sort");

  return (
    <>
      <div className="bg-pink pt-4 pb-10">
        <div className="page">
          <h1 className="display mb-6 text-4xl sm:text-5xl">Find events</h1>
          <SearchTicket key={basicsQuery(basics).toString()} initial={basics} onSearch={searchBasics} />
        </div>
      </div>

      <div className="page">
        <div className="flex flex-wrap items-end gap-x-10 gap-y-6 border-b border-line py-7">
          <fieldset>
            <legend className="mb-1.5 text-sm font-semibold">Category</legend>
            <div className="flex flex-wrap gap-2">
              {[["", "All"], ...Object.entries(CATEGORIES).map(([k, c]) => [k, c.many])].map(([key, name]) => {
                const on = get("category") === key;
                return (
                  <label key={key} className={`inline-flex min-h-12 cursor-pointer items-center rounded-md px-4 font-semibold transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-green ${
                    on ? CATEGORIES[key as Category]?.paper ?? "bg-green text-white" : "bg-white ring-1 ring-line ring-inset hover:bg-wash"}`}>
                    <input type="radio" name="category" className="sr-only" checked={on} onChange={() => change({ category: key })} />
                    {name}
                  </label>
                );
              })}
            </div>
          </fieldset>
          <PriceFilter key={get("minPrice") + "-" + get("maxPrice")} min={number("minPrice")} max={number("maxPrice")} onChange={change} />
          <label className="text-sm font-semibold">Rating
            <select value={get("minRating")} onChange={(e) => change({ minRating: e.target.value })} className={select}>
              <option value="">Any</option><option value="3">3 and up</option><option value="4">4 and up</option><option value="4.5">4.5 and up</option>
            </select>
          </label>
          <label className="text-sm font-semibold">Sort by
            <select value={get("sort")} onChange={(e) => change({ sort: e.target.value })} className={select}>
              {SORTS.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
            </select>
          </label>
        </div>

        {error ? (
          <Empty title={error instanceof ApiError && error.status === 422 ? "Check your search" : "Search is taking a break"}
            action={<><Button onClick={() => refetch()}>Search again</Button>{filtered && <Button kind="outline" onClick={() => setParams({})}>Clear filters</Button>}</>}>
            {errorText(error)}{error instanceof ApiError && error.code === "SEARCH_UNAVAILABLE" && " Your tickets and bookings still work."}
          </Empty>
        ) : data?.items.length === 0 ? (
          <Empty title="Nothing matches" action={<Button onClick={() => setParams({})}>Clear all filters</Button>}>
            No event has {plural(quantity, "ticket")} left for this search. Try other dates, fewer tickets or a wider price range.
          </Empty>
        ) : (
          <>
            <h2 aria-live="polite" className="py-7 text-lg font-semibold">
              {data ? `${plural(data.totalItems, "event")} with at least ${plural(quantity, "ticket")} left` : "Looking for events"}
            </h2>
            <div className={`${cardGrid} transition-opacity ${isPlaceholderData ? "opacity-50" : ""}`}>
              {data ? data.items.map((e, i) => <EventCard key={e.id} event={e} eager={i < 4} />)
                : Array.from({ length: 8 }, (_, i) => <CardSkeleton key={i} />)}
            </div>
            {data && <Pager page={page} pages={data.totalPages} onPage={(p) => {
              setParams((old) => { const next = new URLSearchParams(old); next.set("page", String(p)); return next; });
              scrollTo({ top: 0 });
            }} />}
          </>
        )}
      </div>
    </>
  );
}

const select = "mt-1.5 block min-h-12 rounded-md border border-ink/45 bg-white px-3 text-base font-normal hover:border-ink";

function PriceFilter({ min, max, onChange }: { min?: number; max?: number; onChange: (v: Record<string, string>) => void }) {
  const [from, setFrom] = useState(min === undefined ? "" : String(min / 100));
  const [to, setTo] = useState(max === undefined ? "" : String(max / 100));
  const [low, high] = [parseMoney(from), parseMoney(to)];
  const wrong = (from !== "" && low === null) || (to !== "" && high === null) || (low !== null && high !== null && low > high);
  const apply = (e?: FormEvent) => {
    e?.preventDefault();
    if (!wrong && ((low ?? undefined) !== min || (high ?? undefined) !== max)) onChange({ minPrice: low?.toString() ?? "", maxPrice: high?.toString() ?? "" });
  };
  const box = "num mt-1.5 min-h-12 w-24 rounded-md border bg-white px-3 text-base font-normal placeholder:text-ink-soft " + (wrong ? "border-2 border-error" : "border-ink/45 hover:border-ink");
  return (
    <form onSubmit={apply} onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) apply(); }}>
      <fieldset aria-describedby={wrong ? "price-error" : undefined}>
        <legend className="text-sm font-semibold">Ticket price (₺)</legend>
        <div className="flex items-center gap-2">
          <input aria-label="Lowest price" inputMode="decimal" placeholder="Min" value={from} onChange={(e) => setFrom(e.target.value)} className={box} />
          <span className="mt-1.5">to</span>
          <input aria-label="Highest price" inputMode="decimal" placeholder="Max" value={to} onChange={(e) => setTo(e.target.value)} className={box} />
          <button className="sr-only">Apply price</button>
        </div>
        {wrong && <p id="price-error" role="alert" className="mt-1.5 max-w-56 text-sm font-medium text-error">Enter amounts such as 450, lowest first.</p>}
      </fieldset>
    </form>
  );
}
