/** Decorative: the name is always beside it. */
export function AgentAvatar({ name }: { name: string }) {
  // Array.from and not name[0], which would cut an emoji in half
  const initial = Array.from(name.trim())[0]?.toUpperCase();
  return (
    <span
      aria-hidden
      className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-accent font-medium text-accent-foreground"
    >
      {initial}
    </span>
  );
}
