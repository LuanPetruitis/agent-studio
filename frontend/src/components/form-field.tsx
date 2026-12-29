import type { ReactNode } from "react";

import { Label } from "@/components/ui/label";

/** A control with its label. Below it, the hint, or the error when there is one. */
export function Field({
  id,
  label,
  hint,
  error,
  children,
}: {
  id: string;
  label: string;
  hint?: ReactNode;
  error?: string;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      {children}
      <p
        id={`${id}-help`}
        className={error ? "text-sm text-destructive" : "text-sm text-muted-foreground"}
      >
        {error ?? hint}
      </p>
    </div>
  );
}

/** Disabled elements cannot receive focus, so it waits until the form is enabled again. */
export function focusFirstError(form: HTMLFormElement | null) {
  requestAnimationFrame(() => form?.querySelector<HTMLElement>("[aria-invalid=true]")?.focus());
}
