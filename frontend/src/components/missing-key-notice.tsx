"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { buttonVariants } from "@/components/ui/button";
import { providerOf } from "@/lib/agents";
import { listKeys, type Provider } from "@/lib/provider-keys";

/** Warns that the user has no key for this model. Silent while it does not know. */
export function MissingKeyNotice({ model }: { model: string }) {
  const [saved, setSaved] = useState<Provider[] | null>(null);

  useEffect(() => {
    // Next.js hides pages instead of destroying them, and runs this again when they come back:
    // the warning leaves after the key is saved in the settings
    const controller = new AbortController();
    listKeys(controller.signal)
      .then((keys) => setSaved(keys.map((key) => key.provider)))
      .catch(() => {}); // only a warning: the API checks again when the message is sent
    return () => controller.abort();
  }, []);

  const provider = providerOf(model);
  if (saved === null || !provider || saved.includes(provider.id)) return null;
  return (
    <div role="status" className="flex flex-col gap-3 rounded-lg border bg-muted p-3 text-sm">
      <p>
        Este modelo é da {provider.company}, e você ainda não cadastrou uma chave dela. Sem a chave, o
        agente não responde.
      </p>
      <SettingsLink />
    </div>
  );
}

export function SettingsLink() {
  return (
    <Link href="/settings" className={buttonVariants({ variant: "outline", className: "w-fit" })}>
      Abrir Configurações
    </Link>
  );
}
