import { type FormEvent, type ReactNode, useState } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router";
import { Guilloche } from "../components/Guilloche";
import { Alert, Button, Field, useTitle } from "../components/ui";
import { authMessage, confirmSignUp, requestPasswordReset, resendCode, resetPassword, signUp, useAuth } from "../lib/auth";

/** Where to go after signing in. Only paths of this site, never another address. */
function useNext(): [string, string] {
  const [params] = useSearchParams();
  const next = params.get("next") ?? "";
  const safe = /^\/(?![/\\])/.test(next) ? next : "";
  return [safe, safe ? `?next=${encodeURIComponent(safe)}` : ""];
}

function useForm(action: () => Promise<void>) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(undefined);
    try { await action(); } catch (problem) { setError(problem); } finally { setBusy(false); }
  };
  return { busy, error, setError, submit };
}

function Shell({ title, children, foot }: { title: string; children: ReactNode; foot?: ReactNode }) {
  useTitle(title);
  return (
    <div className="relative -mb-24 flex-1 overflow-hidden bg-pink">
      <Guilloche seed="account" className="-bottom-60 -left-40 w-[52rem] opacity-15" />
      <div className="page relative grid items-start gap-x-16 gap-y-8 py-10 md:min-h-[38rem] md:grid-cols-2 md:py-20">
        <h1 className="display text-5xl lg:text-7xl">{title}</h1>
        <div className="rounded-sm bg-white p-6 shadow-[0_24px_40px_-20px_rgb(43_10_26/0.45)] sm:p-9">
          {children}
          {foot && <div className="mt-7 border-t border-line pt-5">{foot}</div>}
        </div>
      </div>
    </div>
  );
}
const textLink = "font-semibold underline decoration-2 underline-offset-4";

function Email({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return <Field label="Email">{(p) => <input {...p} type="email" required autoComplete="username" value={value} onChange={(e) => onChange(e.target.value)} />}</Field>;
}
function NewPassword({ value, onChange, label = "Password" }: { value: string; onChange: (v: string) => void; label?: string }) {
  return (
    <Field label={label} hint="At least 10 characters, with upper case, lower case and a number.">
      {(p) => <input {...p} type="password" required minLength={10} autoComplete="new-password" value={value} onChange={(e) => onChange(e.target.value)} />}
    </Field>
  );
}
function Code({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return <Field label="Code from the email">{(p) => <input {...p} required inputMode="numeric" autoComplete="one-time-code" value={value} onChange={(e) => onChange(e.target.value)} className={p.className + " num text-xl tracking-[0.2em]"} />}</Field>;
}

export function SignInPage() {
  const { user, signIn } = useAuth();
  const [next, query] = useNext();
  const navigate = useNavigate();
  const state = useLocation().state as { email?: string; message?: string } | null;
  const [email, setEmail] = useState(state?.email ?? "");
  const [password, setPassword] = useState("");
  const form = useForm(async () => {
    if (await signIn(email, password) === "done") return;
    await resendCode(email); // signing in does not send a code by itself
    navigate("/confirm" + query, { state: { email } });
  });
  if (user) return <Navigate to={next || (user.organizer ? "/organizer" : "/")} replace />;
  return (
    <Shell title="Sign in" foot={<p>New to Gişe? <Link to={"/sign-up" + query} className={textLink}>Create an account</Link> and pay 15% less.</p>}>
      <form onSubmit={form.submit} className="space-y-5">
        {state?.message && <Alert kind="success">{state.message}</Alert>}
        <Email value={email} onChange={setEmail} />
        <Field label="Password">{(p) => <input {...p} type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />}</Field>
        {!!form.error && <Alert>{authMessage(form.error)}</Alert>}
        <div className="flex flex-wrap items-center justify-between gap-4">
          <Button type="submit" busy={form.busy}>Sign in</Button>
          <Link to={"/reset-password" + query} className={textLink}>Forgot your password?</Link>
        </div>
      </form>
    </Shell>
  );
}

export function SignUpPage() {
  const [, query] = useNext();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const form = useForm(async () => {
    await signUp(name, email, password);
    navigate("/confirm" + query, { state: { email } });
  });
  return (
    <Shell title="Join and pay 15% less" foot={<p>Already a member? <Link to={"/sign-in" + query} className={textLink}>Sign in</Link></p>}>
      <form onSubmit={form.submit} className="space-y-5">
        <Field label="Name">{(p) => <input {...p} required maxLength={40} autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} />}</Field>
        <Email value={email} onChange={setEmail} />
        <NewPassword value={password} onChange={setPassword} />
        {!!form.error && <Alert>{authMessage(form.error)}</Alert>}
        <Button type="submit" busy={form.busy}>Create account</Button>
      </form>
    </Shell>
  );
}

export function ConfirmPage() {
  const [, query] = useNext();
  const navigate = useNavigate();
  const known = (useLocation().state as { email?: string } | null)?.email;
  const [email, setEmail] = useState(known ?? "");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const form = useForm(async () => {
    await confirmSignUp(email, code);
    navigate("/sign-in" + query, { state: { email, message: "Your email is confirmed. You can sign in now." }, replace: true });
  });
  const resend = async () => {
    form.setError(undefined);
    try { await resendCode(email); setSent(true); } catch (e) { form.setError(e); }
  };
  return (
    <Shell title="Check your email" foot={<Button kind="quiet" disabled={!email} onClick={resend}>Send a new code</Button>}>
      <form onSubmit={form.submit} className="space-y-5">
        {known ? <p>We sent a code to <b>{known}</b>. Enter it to finish your account.</p> : <Email value={email} onChange={setEmail} />}
        <Code value={code} onChange={setCode} />
        {sent && !form.error && <Alert kind="success">A new code is on its way.</Alert>}
        {!!form.error && <Alert>{authMessage(form.error)}</Alert>}
        <Button type="submit" busy={form.busy}>Confirm email</Button>
      </form>
    </Shell>
  );
}

export function ResetPage() {
  const [, query] = useNext();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const form = useForm(async () => {
    if (!sent) { await requestPasswordReset(email); setSent(true); return; }
    await resetPassword(email, code, password);
    navigate("/sign-in" + query, { state: { email, message: "Your password is changed. Sign in with the new one." }, replace: true });
  });
  return (
    <Shell title="New password" foot={<Link to={"/sign-in" + query} className={textLink}>Back to sign in</Link>}>
      <form onSubmit={form.submit} className="space-y-5">
        {sent ? (
          <><p>If <b>{email}</b> has an account, a code is on its way.</p><Code value={code} onChange={setCode} /><NewPassword label="New password" value={password} onChange={setPassword} /></>
        ) : <Email value={email} onChange={setEmail} />}
        {!!form.error && <Alert>{authMessage(form.error)}</Alert>}
        <Button type="submit" busy={form.busy}>{sent ? "Change password" : "Send code"}</Button>
      </form>
    </Shell>
  );
}
