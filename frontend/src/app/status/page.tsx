import type { Metadata } from "next";

import { ApiStatus } from "@/components/api-status";

export const metadata: Metadata = { title: "Status" };

export default function StatusPage() {
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <h1 className="text-2xl font-semibold tracking-tight">Status</h1>
      <ApiStatus />
    </div>
  );
}
