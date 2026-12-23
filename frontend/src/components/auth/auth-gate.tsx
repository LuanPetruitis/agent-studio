"use client";

import { createContext, type ReactNode, useContext, useEffect, useState } from "react";

import { ApiStatus } from "@/components/api-status";
import { SignInScreen } from "@/components/auth/sign-in-screen";
import { Notice } from "@/components/notice";
import { Button } from "@/components/ui/button";
import { onSignedOut } from "@/lib/api";
import { getUser, restartApp, type User } from "@/lib/auth";

type State =
  | { kind: "loading" }
  | { kind: "signed-out" }
  // expired: the session ended while the person was using the app
  | { kind: "signed-in"; user: User; expired: boolean }
  | { kind: "failed" };

const UserContext = createContext<User | null>(null);

export function useUser(): User {
  const user = useContext(UserContext);
  if (!user) throw new Error("useUser only works inside AuthGate");
  return user;
}

/** Shows the app only to who is signed in. The real protection is in the API. */
export function AuthGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    getUser(controller.signal)
      .then((user) =>
        setState(user ? { kind: "signed-in", user, expired: false } : { kind: "signed-out" }),
      )
      .catch(() => {
        if (!controller.signal.aborted) setState({ kind: "failed" });
      });
    return () => controller.abort();
  }, [attempt]);

  useEffect(
    () =>
      onSignedOut(() =>
        setState((current) =>
          current.kind === "signed-in" ? { ...current, expired: true } : current,
        ),
      ),
    [],
  );

  function enter(user: User) {
    // Someone else: what is in the memory of the page belongs to the previous person
    if (state.kind === "signed-in" && state.user.id !== user.id) restartApp();
    else setState({ kind: "signed-in", user, expired: false });
  }

  if (state.kind === "loading") {
    return <p className="m-auto p-8 text-muted-foreground">Carregando…</p>;
  }

  if (state.kind === "failed") {
    return (
      <main className="m-auto w-full max-w-md space-y-4 p-4">
        <Notice>
          <p>Não foi possível falar com a API.</p>
          <Button
            variant="outline"
            className="w-fit"
            onClick={() => {
              setState({ kind: "loading" });
              setAttempt((current) => current + 1);
            }}
          >
            Tentar de novo
          </Button>
        </Notice>
        <ApiStatus />
      </main>
    );
  }

  if (state.kind === "signed-out") return <SignInScreen onSignIn={enter} />;

  return (
    <UserContext value={state.user}>
      {state.expired && <SignInScreen onSignIn={enter} expiredEmail={state.user.email} />}
      {/* Hidden, not removed: what the person was typing must be here when they come back */}
      <div className={state.expired ? "hidden" : "contents"}>{children}</div>
    </UserContext>
  );
}
