import { accessToken } from "./auth";
import type {
  Booking, Cursored, EventDetail, EventSummary, Notification, Occurrence, Paged, Quote, Review, TicketCategory,
} from "./types";

const BASE = import.meta.env.VITE_API_URL;

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: Record<string, unknown> | null = null,
  ) {
    super(message);
  }
}

interface Options {
  method?: "GET" | "POST" | "PUT" | "PATCH";
  body?: unknown;
  headers?: Record<string, string>;
  auth?: boolean;
}

async function call<T>(path: string, { method = "GET", body, headers = {}, auth = true }: Options = {}): Promise<T> {
  const token = auth ? await accessToken() : null;
  if (auth && !token) throw new ApiError(401, "UNAUTHENTICATED", "Sign in to continue.");
  let response: Response;
  try {
    response = await fetch(BASE + path, {
      method,
      headers: {
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...headers,
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "NETWORK", "We could not reach Gişe. Check your connection and try again.");
  }
  const data = await response.json().catch(() => null);
  if (response.ok) return data as T;
  if (data?.error) throw new ApiError(response.status, data.error.code, data.error.message, data.error.details);
  // Answers of the gateway itself do not have our error body.
  if (response.status === 429) throw new ApiError(429, "RATE_LIMITED", "That was a lot of requests. Wait a minute and try again.");
  if (response.status === 401) throw new ApiError(401, "UNAUTHENTICATED", "Your session has ended. Sign in again.");
  throw new ApiError(response.status, "UNAVAILABLE", "This is not available right now. Try again in a minute.");
}

export interface SearchParams {
  q?: string;
  dateFrom?: string;
  dateTo?: string;
  quantity?: number;
  minPrice?: number;
  maxPrice?: number;
  category?: string;
  minRating?: number;
  sort?: string;
  page?: number;
  pageSize?: number;
}

function query(params: object): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value !== undefined && value !== "") search.set(key, String(value));
  const text = search.toString();
  return text ? "?" + text : "";
}

export type EventInput = Pick<EventDetail, "name" | "category" | "venue" | "city" | "description">;
export interface OccurrenceInput { startsAt: string; salesOpenAt: string; salesCloseAt: string }
export interface CategoryInput { name: string; price: number; capacity: number }

export const api = {
  searchEvents: (params: SearchParams) => call<Paged<EventSummary>>("/events" + query(params), { auth: false }),
  event: (id: string) => call<EventDetail>(`/events/${id}`, { auth: false }),
  availability: (id: string) => call<Occurrence[]>(`/events/${id}/availability`, { auth: false }),
  reviews: (id: string, cursor?: string) =>
    call<Cursored<Review>>(`/events/${id}/reviews` + query({ limit: 6, cursor }), { auth: false }),
  addReview: (id: string, body: { author: string; rating: number; comment: string }) =>
    call<Review>(`/events/${id}/reviews`, { method: "POST", body }),

  quote: (categoryId: string, quantity: number) => call<Quote>("/quotes", { method: "POST", body: { categoryId, quantity } }),
  book: (body: { categoryId: string; quantity: number; expectedTotal: number }, idempotencyKey: string) =>
    call<Booking>("/bookings", { method: "POST", body, headers: { "Idempotency-Key": idempotencyKey } }),
  bookings: (page: number) => call<Paged<Booking>>("/bookings" + query({ page, pageSize: 20 })),
  booking: (reference: string) => call<Booking>(`/bookings/${reference}`),
  cancelBooking: (reference: string) => call<Booking>(`/bookings/${reference}/cancel`, { method: "POST" }),
  notifications: (cursor?: string) => call<Cursored<Notification>>("/notifications" + query({ limit: 20, cursor })),

  myEvents: (cursor?: string) => call<Cursored<EventDetail>>("/organizer/events" + query({ limit: 20, cursor })),
  myEvent: (id: string) => call<EventDetail>(`/organizer/events/${id}`),
  createEvent: (body: EventInput) => call<EventDetail>("/events", { method: "POST", body }),
  updateEvent: (id: string, body: Partial<EventInput> & { status?: "PUBLISHED" | "ARCHIVED" }) =>
    call<EventDetail>(`/events/${id}`, { method: "PATCH", body }),
  myOccurrences: (id: string) => call<Occurrence[]>(`/organizer/events/${id}/occurrences`),
  addOccurrence: (id: string, body: OccurrenceInput & { categories: CategoryInput[] }) =>
    call<Occurrence>(`/events/${id}/occurrences`, { method: "POST", body }),
  updateOccurrence: (id: string, body: OccurrenceInput) => call<Occurrence>(`/occurrences/${id}`, { method: "PATCH", body }),
  addCategory: (occurrenceId: string, body: CategoryInput) =>
    call<TicketCategory>(`/occurrences/${occurrenceId}/ticket-categories`, { method: "POST", body }),
  updateCategory: (id: string, body: CategoryInput) =>
    call<TicketCategory>(`/ticket-categories/${id}`, { method: "PATCH", body }),
  eventBookings: (id: string, page: number) =>
    call<Paged<Booking>>(`/organizer/events/${id}/bookings` + query({ page, pageSize: 20 })),

  /** Signed form from the API, image straight to S3, then ask the API to check it and use it. */
  async uploadPoster(id: string, file: File): Promise<EventDetail> {
    const form = await call<{ uploadId: string; url: string; fields: Record<string, string> }>(
      `/events/${id}/poster-uploads`, { method: "POST", body: { contentType: file.type } });
    const data = new FormData();
    for (const [key, value] of Object.entries(form.fields)) data.append(key, value);
    data.append("file", file);
    const failed = new ApiError(0, "UPLOAD_FAILED", "The image did not upload. Check your connection and try again.");
    const sent = await fetch(form.url, { method: "POST", body: data }).catch(() => { throw failed; });
    if (!sent.ok) throw failed;
    return call<EventDetail>(`/events/${id}/poster`, { method: "PUT", body: { uploadId: form.uploadId } });
  },
};
