import { cn } from "@/lib/utils";

/** A message that screen readers announce as soon as it appears. */
export function Notice({
  tone = "error",
  className,
  ...props
}: React.ComponentProps<"div"> & { tone?: "error" | "success" }) {
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={cn(
        "flex flex-col gap-3 rounded-lg border p-3 text-sm",
        tone === "error" ? "border-destructive/40 bg-destructive/5" : "bg-muted",
        className,
      )}
      {...props}
    />
  );
}
