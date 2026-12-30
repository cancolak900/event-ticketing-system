import { Bell, Menu, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, Navigate, NavLink, Outlet, ScrollRestoration, useLocation } from "react-router";
import { useAuth } from "../lib/auth";
import { ButtonLink, Empty } from "./ui";

const link = ({ isActive }: { isActive: boolean }) =>
  `inline-flex min-h-11 items-center gap-2 font-semibold decoration-[3px] underline-offset-8 hover:underline ${isActive ? "underline" : ""}`;

function Links() {
  const { user, ready, signOut } = useAuth();
  return (
    <>
      <NavLink to="/events" end className={link}>Find events</NavLink>
      {user?.organizer && <NavLink to="/organizer" className={link}>My events</NavLink>}
      {user && !user.organizer && (
        <>
          <NavLink to="/tickets" className={link}>My tickets</NavLink>
          <NavLink to="/notifications" className={link}><Bell className="size-5" aria-hidden />Notifications</NavLink>
        </>
      )}
      <span className="hidden flex-1 md:block" />
      {ready && (user ? (
        <>
          <span className="max-w-56 truncate text-sm">{user.name || user.email}</span>
          <button type="button" onClick={signOut} className={link({ isActive: false })}>Sign out</button>
        </>
      ) : (
        <>
          <NavLink to="/sign-in" className={link}>Sign in</NavLink>
          <ButtonLink to="/sign-up" kind="ink" className="min-h-11 px-5">Create account</ButtonLink>
        </>
      ))}
    </>
  );
}

export function Layout() {
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(false), [pathname]);
  useEffect(() => {
    const root = document.documentElement;
    const update = () => root.classList.toggle("near-footer", scrollY > (root.scrollHeight - innerHeight) / 2 && scrollY > 0);
    addEventListener("scroll", update, { passive: true });
    return () => removeEventListener("scroll", update);
  }, []);

  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only z-50 bg-ink p-3 text-white focus:not-sr-only focus:fixed">Skip to content</a>
      <header className="relative z-20 bg-pink">
        <div className="page flex min-h-[4.5rem] items-center gap-9">
          <Link to="/" className="display text-[1.75rem]" aria-label="Gişe, home">Gişe</Link>
          <nav aria-label="Main" className="hidden flex-1 items-center gap-8 md:flex"><Links /></nav>
          <button type="button" aria-expanded={open} aria-controls="menu" onClick={() => setOpen(!open)}
            className="ml-auto inline-flex size-12 items-center justify-center md:hidden">
            {open ? <X aria-hidden /> : <Menu aria-hidden />}
            <span className="sr-only">Menu</span>
          </button>
        </div>
        {open && (
          <nav id="menu" aria-label="Main" className="page absolute inset-x-0 top-full flex flex-col items-start gap-3 bg-pink pt-2 pb-7 text-lg shadow-[0_18px_24px_-12px_rgb(43_10_26/0.35)] md:hidden">
            <Links />
          </nav>
        )}
      </header>
      <main id="main" className="flex flex-1 flex-col"><Outlet /></main>
      <footer className="mt-24 bg-ink text-pink">
        <div className="page flex flex-wrap items-end justify-between gap-x-16 gap-y-8 py-14">
          <p className="display text-6xl sm:text-8xl">Gişe</p>
          <p className="max-w-sm">Members pay 15% less on every ticket. Changed your mind? Cancel for a full refund until 24 hours before the start.</p>
        </div>
      </footer>
      <ScrollRestoration />
    </div>
  );
}

function useSignInAddress() {
  const { pathname, search } = useLocation();
  return `/sign-in?next=${encodeURIComponent(pathname + search)}`;
}

export function RequireCustomer() {
  const { user, ready } = useAuth();
  const signIn = useSignInAddress();
  if (!ready) return null;
  if (!user) return <Navigate to={signIn} replace />;
  if (user.organizer) {
    return (
      <div className="page"><Empty title="This is for customers" action={<ButtonLink to="/organizer">Go to my events</ButtonLink>}>
        You are signed in as an organizer. Use a customer account to book tickets.
      </Empty></div>
    );
  }
  return <Outlet />;
}

export function RequireOrganizer() {
  const { user, ready } = useAuth();
  const signIn = useSignInAddress();
  if (!ready) return null;
  if (!user) return <Navigate to={signIn} replace />;
  if (!user.organizer) {
    return (
      <div className="page"><Empty title="This is for organizers" action={<ButtonLink to="/events">Find events</ButtonLink>}>
        Your account can book tickets but cannot manage events.
      </Empty></div>
    );
  }
  return <Outlet />;
}
