import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, Navigate, RouterProvider } from "react-router";
import { Layout, RequireCustomer, RequireOrganizer } from "./components/Layout";
import "./index.css";
import { ApiError } from "./lib/api";
import { AuthProvider } from "./lib/auth";
import { ConfirmPage, ResetPage, SignInPage, SignUpPage } from "./pages/AccountPages";
import { CheckoutPage } from "./pages/CheckoutPage";
import { EventPage } from "./pages/EventPage";
import { HomePage } from "./pages/HomePage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { SearchPage } from "./pages/SearchPage";
import { TicketPage } from "./pages/TicketPage";
import { TicketsPage } from "./pages/TicketsPage";

const queries = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      // A refusal will not change by asking again; a hiccup might.
      retry: (count, error) => count < 1 && (!(error instanceof ApiError) || error.status === 0),
    },
  },
});

// Visitors do not download the organizer pages.
const router = createBrowserRouter([
  {
    element: <Layout />,
    errorElement: <NotFoundPage crashed />,
    children: [
      { index: true, element: <HomePage /> },
      { path: "events", element: <SearchPage /> },
      { path: "events/:id", element: <EventPage /> },
      { path: "sign-in", element: <SignInPage /> },
      { path: "sign-up", element: <SignUpPage /> },
      { path: "confirm", element: <ConfirmPage /> },
      { path: "reset-password", element: <ResetPage /> },
      {
        element: <RequireCustomer />,
        children: [
          { path: "events/:id/book", element: <CheckoutPage /> },
          { path: "tickets", element: <TicketsPage /> },
          { path: "tickets/:reference", element: <TicketPage /> },
          { path: "notifications", element: <NotificationsPage /> },
        ],
      },
      {
        path: "organizer",
        element: <RequireOrganizer />,
        children: [
          { index: true, lazy: async () => ({ Component: (await import("./pages/organizer/MyEventsPage")).MyEventsPage }) },
          { path: "events/new", lazy: async () => ({ Component: (await import("./pages/organizer/NewEventPage")).NewEventPage }) },
          {
            path: "events/:id",
            lazy: async () => ({ Component: (await import("./pages/organizer/ManageEvent")).ManageEvent }),
            children: [
              { index: true, element: <Navigate to="details" replace /> },
              { path: "details", lazy: async () => ({ Component: (await import("./pages/organizer/DetailsTab")).DetailsTab }) },
              { path: "dates", lazy: async () => ({ Component: (await import("./pages/organizer/DatesTab")).DatesTab }) },
              { path: "bookings", lazy: async () => ({ Component: (await import("./pages/organizer/BookingsTab")).BookingsTab }) },
            ],
          },
        ],
      },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
]);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queries}>
      <AuthProvider>
        <RouterProvider router={router} />
      </AuthProvider>
    </QueryClientProvider>
  </StrictMode>,
);
