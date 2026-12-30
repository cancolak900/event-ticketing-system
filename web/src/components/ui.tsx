import { CircleAlert, CircleCheck, LoaderCircle, Star } from "lucide-react";
import { type ComponentProps, type ReactNode, useEffect, useId } from "react";
import { Link, type LinkProps } from "react-router";
import { ApiError } from "../lib/api";
import { plural } from "../lib/format";

const look = {
  primary: "bg-green text-white hover:bg-green-dark",
  ink: "bg-ink text-white hover:bg-[#4a1730]",
  outline: "bg-white text-ink ring-2 ring-inset ring-ink hover:bg-wash",
  danger: "bg-white text-error ring-2 ring-inset ring-error hover:bg-error-wash",
  quiet: "text-ink underline decoration-2 underline-offset-4 hover:decoration-green",
};
type Look = keyof typeof look;
const shape = (kind: Look, className = "") =>
  `inline-flex min-h-12 items-center justify-center gap-2 font-semibold transition-colors duration-150 ` +
  `disabled:cursor-not-allowed disabled:opacity-55 ${kind === "quiet" ? "px-1" : "rounded-md px-6"} ${look[kind]} ${className}`;

export function Button({ kind = "primary", busy, className, children, disabled, ...rest }:
  ComponentProps<"button"> & { kind?: Look; busy?: boolean }) {
  return (
    <button type="button" {...rest} disabled={disabled || busy} aria-busy={busy} className={shape(kind, className)}>
      {busy && <LoaderCircle className="size-5 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function ButtonLink({ kind = "primary", className, ...rest }: LinkProps & { kind?: Look; className?: string }) {
  return <Link {...rest} className={shape(kind, className)} />;
}

export const inputClass =
  "min-h-12 w-full rounded-md border border-ink/45 bg-white px-3.5 text-ink placeholder:text-ink-soft " +
  "hover:border-ink aria-invalid:border-2 aria-invalid:border-error disabled:bg-wash disabled:text-ink-soft";

interface FieldProps {
  label: string;
  hint?: ReactNode;
  error?: string;
  className?: string;
  children: (props: { id: string; "aria-describedby"?: string; "aria-invalid"?: boolean; className: string }) => ReactNode;
}

export function Field({ label, hint, error, className = "", children }: FieldProps) {
  const id = useId();
  const note = error ?? hint;
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1.5 block text-sm font-semibold">{label}</label>
      {children({ id, className: inputClass, "aria-describedby": note ? id + "-note" : undefined, "aria-invalid": error ? true : undefined })}
      {note && <p id={id + "-note"} className={`mt-1.5 text-sm ${error ? "font-medium text-error" : "text-ink-soft"}`}>{note}</p>}
    </div>
  );
}

export function Alert({ kind = "error", title, children }: { kind?: "error" | "success" | "info"; title?: string; children?: ReactNode }) {
  const Icon = kind === "success" ? CircleCheck : CircleAlert;
  const colours = { error: "bg-error-wash text-error", success: "bg-green-wash text-green-dark", info: "bg-wash text-ink" }[kind];
  return (
    <div role={kind === "error" ? "alert" : "status"} className={`flex gap-3 rounded-md p-4 ${colours}`}>
      <Icon className="mt-0.5 size-5 shrink-0" aria-hidden />
      <div className="min-w-0 space-y-1">
        {title && <p className="font-bold">{title}</p>}
        {children && <div>{children}</div>}
      </div>
    </div>
  );
}

export const errorText = (error: unknown) =>
  error instanceof ApiError ? error.message : "Something went wrong. Try again.";

/** Messages of the API for single fields, by field name. */
export function fieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || !Array.isArray(error.details?.fields)) return {};
  return Object.fromEntries((error.details.fields as { field: string; message: string }[]).map((f) => [f.field, f.message]));
}

/** Full-width message for a page or section that has nothing else to show. */
export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="max-w-xl py-14">
      <h2 className="display text-3xl">{title}</h2>
      {children && <div className="mt-4 text-lg text-ink-soft">{children}</div>}
      {action && <div className="mt-7 flex flex-wrap gap-4">{action}</div>}
    </div>
  );
}

export function LoadError({ error, retry }: { error: unknown; retry: () => void }) {
  return <Empty title="This did not load" action={<Button onClick={retry}>Try again</Button>}>{errorText(error)}</Empty>;
}

export const Skeleton = ({ className = "" }: { className?: string }) =>
  <div aria-hidden className={`animate-pulse rounded-sm bg-line/70 ${className}`} />;

export function Rating({ value, count, className = "" }: { value: number | null; count: number; className?: string }) {
  if (value === null) return <span className={`text-ink-soft ${className}`}>No reviews yet</span>;
  return (
    <span className={`inline-flex items-center gap-1.5 num ${className}`}>
      <Star className="size-4 fill-current" aria-hidden />
      <span className="sr-only">Rated</span>
      <b className="font-bold">{value.toFixed(1)}</b>
      <span className="opacity-80">({plural(count, "review")})</span>
    </span>
  );
}

export function Stars({ value }: { value: number }) {
  return (
    <span role="img" aria-label={`${value} out of 5`} className="inline-flex gap-0.5">
      {[1, 2, 3, 4, 5].map((n) => <Star key={n} aria-hidden className={`size-4 ${n <= value ? "fill-ink" : "text-ink/30"}`} />)}
    </span>
  );
}

export function Pager({ page, pages, onPage }: { page: number; pages: number; onPage: (page: number) => void }) {
  if (pages < 2) return null;
  return (
    <nav aria-label="Pages" className="mt-12 flex items-center gap-5">
      <Button kind="outline" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</Button>
      <span className="num">Page {page} of {pages}</span>
      <Button kind="outline" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</Button>
    </nav>
  );
}

export function useTitle(title: string) {
  useEffect(() => { document.title = title ? `${title} | Gişe` : "Gişe: concert, theatre and sport tickets"; }, [title]);
}
