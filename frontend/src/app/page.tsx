import { ApiStatus } from "@/components/api-status";

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col items-center justify-center gap-8 p-6">
      <header className="space-y-2 text-center">
        <h1 className="text-3xl font-semibold tracking-tight">Agent Studio</h1>
        <p className="text-muted-foreground">
          Crie agentes de IA que respondem em chats, sem escrever código.
        </p>
      </header>
      <ApiStatus />
    </main>
  );
}
