import type { Metadata } from "next";

import { ProviderKeys } from "@/components/settings/provider-keys";

export const metadata: Metadata = { title: "Configurações" };

export default function SettingsPage() {
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <h1 className="text-2xl font-semibold tracking-tight">Configurações</h1>
      <ProviderKeys />
    </div>
  );
}
