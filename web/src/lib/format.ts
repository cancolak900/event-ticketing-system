// Prices are integer kurus. Times arrive in UTC and are always shown in Istanbul time.
const ZONE = "Europe/Istanbul";
const whole = new Intl.NumberFormat("en-GB");
const exact = new Intl.NumberFormat("en-GB", { minimumFractionDigits: 2 });

export function money(kurus: number): string {
  return "₺" + (kurus % 100 === 0 ? whole : exact).format(kurus / 100);
}

/** "450" or "450,50" typed by a person, as kurus. Null when it is not a price. */
export function parseMoney(text: string): number | null {
  const match = /^(\d{1,7})(?:[.,](\d{1,2}))?$/.exec(text.trim());
  return match ? Number(match[1]) * 100 + Number((match[2] ?? "").padEnd(2, "0")) : null;
}

const part = (options: Intl.DateTimeFormatOptions) => {
  const format = new Intl.DateTimeFormat("en-GB", { timeZone: ZONE, ...options });
  return (iso: string) => format.format(new Date(iso));
};
export const weekday = part({ weekday: "short" });
export const day = part({ day: "numeric" });
export const month = part({ month: "short" });
export const time = part({ hour: "2-digit", minute: "2-digit" });
export const shortDate = part({ weekday: "short", day: "numeric", month: "short" });
export const longDate = part({ weekday: "long", day: "numeric", month: "long", year: "numeric" });
export const dateTime = (iso: string) => `${shortDate(iso)}, ${time(iso)}`;

/** Istanbul has had no clock changes since 2016, so its offset is always +03:00. */
export const fromLocalInput = (value: string) => new Date(`${value}:00+03:00`).toISOString();
export const toLocalInput = (iso: string) =>
  new Date(new Date(iso).getTime() + 3 * 3600_000).toISOString().slice(0, 16);

export const plural = (n: number, one: string, many = one + "s") => `${whole.format(n)} ${n === 1 ? one : many}`;
