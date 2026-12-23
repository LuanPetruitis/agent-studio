import { useEffect, useEffectEvent } from "react";

const QUESTION = "Há alterações não salvas. Sair e descartá-las?";

/**
 * Ask before losing what was typed. onDiscard runs when the person accepts, because the page may
 * stay alive after they leave. The browser's back button is not covered.
 */
export function useUnsavedWarning(unsaved: boolean, onDiscard: () => void) {
  const discard = useEffectEvent(onDiscard);

  useEffect(() => {
    if (!unsaved) return;

    // Closing or reloading the tab: the browser shows its own text
    function onBeforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault();
    }

    // Links inside the app do not reload the page, so the event above never fires for them
    function onClick(event: MouseEvent) {
      const opensElsewhere = event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0;
      const link = (event.target as Element).closest?.("a[href]");
      if (!link || opensElsewhere || link.getAttribute("target") === "_blank") return;
      // The Next.js link respects preventDefault and does not navigate
      if (window.confirm(QUESTION)) discard();
      else event.preventDefault();
    }

    window.addEventListener("beforeunload", onBeforeUnload);
    // capture: run before the click handler of the Next.js link
    document.addEventListener("click", onClick, { capture: true });
    return () => {
      window.removeEventListener("beforeunload", onBeforeUnload);
      document.removeEventListener("click", onClick, { capture: true });
    };
  }, [unsaved]);
}
