"use client";

import { SparklesIcon } from "lucide-react";
import { type SubmitEvent, useId, useState } from "react";

import { Notice } from "@/components/notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { describeSignInError, logIn, type SignInError, signUp, type User } from "@/lib/auth";

const TEXTS = {
  login: {
    title: "Entrar",
    description: "Use sua conta do Agent Studio.",
    submit: "Entrar",
    question: "Ainda não tem conta?",
    other: "Criar conta",
  },
  signup: {
    title: "Criar conta",
    description: "Seus agentes e conversas ficam só com você.",
    submit: "Criar conta",
    question: "Já tem conta?",
    other: "Entrar",
  },
};

type Props = {
  onSignIn: (user: User) => void;
  /** The session of this person ended while they were using the app. */
  expiredEmail?: string;
};

export function SignInScreen({ onSignIn, expiredEmail }: Props) {
  const [mode, setMode] = useState<keyof typeof TEXTS>("login");
  const [email, setEmail] = useState(expiredEmail ?? "");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<SignInError | null>(null);
  const [sending, setSending] = useState(false);
  const prefix = useId();
  const texts = TEXTS[mode];

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (sending) return;
    setSending(true);
    setError(null);
    try {
      onSignIn(await (mode === "login" ? logIn : signUp)({ email, password }));
    } catch (caught) {
      setError(describeSignInError(caught));
      setSending(false);
    }
  }

  function changeMode() {
    setMode(mode === "login" ? "signup" : "login");
    setError(null);
  }

  return (
    <main className="m-auto w-full max-w-sm space-y-6 p-4">
      <p className="flex items-center justify-center gap-2 text-lg font-semibold">
        <SparklesIcon className="size-6 text-primary" aria-hidden />
        Agent Studio
      </p>
      <Card>
        <CardHeader>
          <CardTitle role="heading" aria-level={1}>
            {texts.title}
          </CardTitle>
          <CardDescription>
            {expiredEmail
              ? "Sua sessão terminou. Entre de novo para continuar de onde parou."
              : texts.description}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {/* noValidate: the backend owns the rules */}
          <form onSubmit={submit} noValidate className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor={`${prefix}-email`}>E-mail</Label>
              <Input
                id={`${prefix}-email`}
                name="email"
                type="email"
                autoComplete="email"
                value={email}
                aria-invalid={error?.fields.email !== undefined}
                aria-describedby={`${prefix}-email-help`}
                onChange={(event) => setEmail(event.target.value)}
              />
              <p id={`${prefix}-email-help`} className="text-sm text-destructive">
                {error?.fields.email}
              </p>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor={`${prefix}-password`}>Senha</Label>
              <Input
                id={`${prefix}-password`}
                name="password"
                type="password"
                // Tells the password manager whether to fill one or to suggest a new one
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                value={password}
                aria-invalid={error?.fields.password !== undefined}
                aria-describedby={`${prefix}-password-help`}
                onChange={(event) => setPassword(event.target.value)}
              />
              <p
                id={`${prefix}-password-help`}
                className={
                  error?.fields.password
                    ? "text-sm text-destructive"
                    : "text-sm text-muted-foreground"
                }
              >
                {error?.fields.password ??
                  (mode === "signup" && "No mínimo 12 caracteres. Uma frase curta funciona bem.")}
              </p>
            </div>
            {error && <Notice>{error.message}</Notice>}
            <Button type="submit" size="lg" className="w-full" disabled={sending}>
              {sending ? "Aguarde…" : texts.submit}
            </Button>
          </form>
        </CardContent>
      </Card>
      {!expiredEmail && (
        <p className="text-center text-sm text-muted-foreground">
          {texts.question}{" "}
          <button
            type="button"
            onClick={changeMode}
            className="font-medium text-primary underline-offset-4 hover:underline"
          >
            {texts.other}
          </button>
        </p>
      )}
    </main>
  );
}
