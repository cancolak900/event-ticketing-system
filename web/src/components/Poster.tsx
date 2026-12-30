import { CATEGORIES } from "../lib/categories";
import type { Category } from "../lib/types";
import { Guilloche } from "./Guilloche";

interface Props {
  event: { id: string; name: string; category: Category; posterUrl: string | null };
  className?: string;
  eager?: boolean;
  /** Joins the poster on this page with the one on the next page during navigation. */
  shared?: boolean;
}

export function Poster({ event, className = "", eager, shared }: Props) {
  const style = shared ? { viewTransitionName: "poster" } : undefined;
  if (event.posterUrl) {
    return (
      <img src={event.posterUrl} alt={`Poster of ${event.name}`} width={960} height={1200} style={style}
        loading={eager ? "eager" : "lazy"} decoding="async"
        className={`aspect-[4/5] w-full bg-wash object-cover ${className}`} />
    );
  }
  return (
    <div style={style} className={`relative flex aspect-[4/5] w-full items-end overflow-hidden ${CATEGORIES[event.category].paper} ${className}`}>
      <Guilloche seed={event.name} className="-right-1/4 -top-[12%] w-[115%] opacity-60" />
      <span className="display relative p-[8%] text-[clamp(1rem,2.2vw,2rem)] wrap-anywhere">{event.name}</span>
    </div>
  );
}
