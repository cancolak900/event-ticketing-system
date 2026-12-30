export type Category = "CONCERT" | "THEATRE" | "SPORT";
export type EventStatus = "DRAFT" | "PUBLISHED" | "ARCHIVED";

export interface EventSummary {
  id: string;
  name: string;
  category: Category;
  venue: string;
  city: string;
  posterUrl: string | null;
  rating: number | null;
  reviewCount: number;
  startsAt: string;
  ticketName: string;
  price: number;
  memberPrice: number;
}

export interface EventDetail {
  id: string;
  name: string;
  category: Category;
  venue: string;
  city: string;
  description: string;
  status: EventStatus;
  posterUrl: string | null;
  rating: number | null;
  reviewCount: number;
}

export interface TicketCategory {
  id: string;
  name: string;
  price: number;
  memberPrice: number;
  capacity: number;
  available: number;
}

export interface Occurrence {
  id: string;
  eventId: string;
  startsAt: string;
  salesOpenAt: string;
  salesCloseAt: string;
  onSale: boolean;
  categories: TicketCategory[];
}

export interface Quote {
  categoryId: string;
  quantity: number;
  unitPrice: number;
  memberUnitPrice: number;
  subtotal: number;
  discount: number;
  total: number;
  available: number;
}

export interface Booking {
  reference: string;
  status: "CONFIRMED" | "CANCELLED";
  eventId: string;
  eventName: string;
  startsAt: string;
  categoryName: string;
  quantity: number;
  unitPrice: number;
  discount: number;
  total: number;
  createdAt: string;
  cancelledAt: string | null;
  cancellable: boolean;
}

export interface Review {
  id: string;
  author: string;
  rating: number;
  comment: string;
  createdAt: string;
}

export interface Notification {
  id: string;
  kind: string;
  title: string;
  text: string;
  reference: string;
  createdAt: string;
}

export interface Paged<T> {
  items: T[];
  page: number;
  pageSize: number;
  totalItems: number;
  totalPages: number;
}

export interface Cursored<T> {
  items: T[];
  nextCursor: string | null;
}
