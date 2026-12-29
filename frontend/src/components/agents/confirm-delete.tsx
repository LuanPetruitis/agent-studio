import { type ReactNode, useState } from "react";

import { Notice } from "@/components/notice";
import { Button } from "@/components/ui/button";

type Props = {
  children: ReactNode;
  onConfirm: () => Promise<void>;
  onCancel: () => void;
};

/** Asks before deleting. It stays open when the deletion fails, to try again. */
export function ConfirmDelete({ children, onConfirm, onCancel }: Props) {
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function confirm() {
    setBusy(true);
    setFailed(false);
    try {
      await onConfirm();
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-2 rounded-lg border p-3 text-sm">
      <p>{children}</p>
      <div className="flex gap-2">
        <Button variant="destructive" size="sm" disabled={busy} onClick={confirm}>
          {busy ? "Apagando…" : "Sim, apagar"}
        </Button>
        <Button variant="ghost" size="sm" disabled={busy} onClick={onCancel}>
          Cancelar
        </Button>
      </div>
      {failed && <Notice>Não foi possível apagar. Tente de novo.</Notice>}
    </div>
  );
}
