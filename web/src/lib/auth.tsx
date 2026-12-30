import { CognitoAuth } from "amazon-cognito-identity-js";
import { useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";

// The password is proven with SRP and never leaves the browser. Cognito issues and refreshes the tokens.
const cognito = new CognitoAuth({
  userPoolId: import.meta.env.VITE_COGNITO_USER_POOL_ID,
  clientId: import.meta.env.VITE_COGNITO_CLIENT_ID,
});
const username = (email: string) => email.trim().toLowerCase();

export interface User {
  email: string;
  name: string;
  organizer: boolean;
}

/** The access token, refreshed when it is about to expire, or null for a visitor. */
export async function accessToken(): Promise<string | null> {
  const { tokens } = await cognito.fetchAuthSession();
  return tokens?.accessToken.toString() ?? null;
}

async function currentUser(): Promise<User | null> {
  const { tokens } = await cognito.fetchAuthSession();
  if (!tokens) return null;
  const groups = tokens.accessToken.payload["cognito:groups"];
  const { email, name } = tokens.idToken?.payload ?? {};
  return {
    email: String(email ?? ""),
    name: String(name ?? ""),
    organizer: Array.isArray(groups) && groups.includes("organizer"),
  };
}

export async function signUp(name: string, email: string, password: string): Promise<void> {
  await cognito.signUp({ username: username(email), password, options: { userAttributes: { email: username(email), name: name.trim() } } });
}
export async function confirmSignUp(email: string, code: string): Promise<void> {
  await cognito.confirmSignUp({ username: username(email), confirmationCode: code.trim() });
}
export async function resendCode(email: string): Promise<void> {
  await cognito.resendSignUpCode({ username: username(email) });
}
export async function requestPasswordReset(email: string): Promise<void> {
  await cognito.resetPassword({ username: username(email) });
}
export async function resetPassword(email: string, code: string, newPassword: string): Promise<void> {
  await cognito.confirmResetPassword({ username: username(email), confirmationCode: code.trim(), newPassword });
}

/** Cognito's own messages are written for developers; these say what to do next. */
export function authMessage(error: unknown): string {
  const { name, message } = error as Error;
  switch (name) {
    case "NotAuthorizedException": return "The email or password is not correct.";
    case "UsernameExistsException": return "There is already an account with this email. Sign in instead.";
    case "CodeMismatchException": return "That code is not correct. Check the latest email from us.";
    case "ExpiredCodeException": return "That code has expired. Ask for a new one.";
    case "InvalidPasswordException": return "Use at least 10 characters with upper case, lower case and a number.";
    case "LimitExceededException":
    case "TooManyRequestsException": return "Too many attempts. Wait a few minutes and try again.";
    case "NetworkError": return "We could not reach the sign-in service. Check your connection.";
    default: return message || "Something went wrong. Try again.";
  }
}

interface AuthValue {
  user: User | null;
  ready: boolean;
  /** Says "unconfirmed" when the email address still has to be confirmed. */
  signIn(email: string, password: string): Promise<"done" | "unconfirmed">;
  signOut(): Promise<void>;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const cache = useQueryClient();

  useEffect(() => {
    currentUser().catch(() => null).then((u) => { setUser(u); setReady(true); });
  }, []);

  const signIn = useCallback(async (email: string, password: string) => {
    const { isSignedIn, nextStep } = await cognito.signIn({ username: username(email), password });
    if (nextStep.signInStep === "CONFIRM_SIGN_UP") return "unconfirmed" as const;
    if (!isSignedIn) throw new Error("Reset your password to sign in.");
    setUser(await currentUser());
    return "done" as const;
  }, []);

  const signOut = useCallback(async () => {
    await cognito.signOut().catch(() => undefined);
    setUser(null);
    cache.clear(); // nothing of this person may stay on screen for the next one
  }, [cache]);

  // Signing out or in another tab counts here too.
  useEffect(() => cognito.listen(({ event }) => {
    if (event === "signedOut" || event === "tokenRefresh_failure") {
      currentUser().catch(() => null).then((u) => { if (!u) { setUser(null); cache.clear(); } });
    }
  }), [cache]);

  const value = useMemo(() => ({ user, ready, signIn, signOut }), [user, ready, signIn, signOut]);
  return <AuthContext value={value}>{children}</AuthContext>;
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth needs AuthProvider");
  return value;
}
