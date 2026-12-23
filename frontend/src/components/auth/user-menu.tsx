"use client";

import { LogOutIcon } from "lucide-react";
import { useState } from "react";

import { useUser } from "@/components/auth/auth-gate";
import { Button } from "@/components/ui/button";
import { logOut, restartApp } from "@/lib/auth";

export function UserMenu() {
  const user = useUser();
  const [state, setState] = useState<"idle" | "leaving" | "failed">("idle");

  async function leave() {
    setState("leaving");
    try {
      await logOut();
      restartApp();
    } catch {
      setState("failed");
    }
  }

  return (
    <div className="flex min-w-0 flex-1 items-center gap-1">
      <span
        role={state === "failed" ? "alert" : undefined}
        title={user.email}
        className="hidden min-w-0 flex-1 truncate px-2 text-sm text-muted-foreground md:block"
      >
        {state === "failed" ? "Não foi possível sair." : user.email}
      </span>
      <Button
        variant="ghost"
        size="icon"
        aria-label="Sair"
        disabled={state === "leaving"}
        onClick={leave}
      >
        <LogOutIcon />
      </Button>
    </div>
  );
}
