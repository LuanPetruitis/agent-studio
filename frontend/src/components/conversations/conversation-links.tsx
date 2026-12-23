import Link from "next/link";

import type { ConversationSummary } from "@/lib/chat";
import { cn } from "@/lib/utils";

const date = (value: string) =>
  new Date(value).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });

export function ConversationLinks({
  conversations,
  currentId,
  showAgent = false,
}: {
  conversations: ConversationSummary[];
  currentId?: string;
  showAgent?: boolean;
}) {
  return (
    <ul className="space-y-1">
      {conversations.map((conversation) => (
        <li key={conversation.id}>
          <Link
            href={`/conversations/${conversation.id}`}
            aria-current={conversation.id === currentId ? "page" : undefined}
            className={cn(
              "block rounded-lg px-3 py-2 text-sm",
              conversation.id === currentId
                ? "bg-accent text-accent-foreground"
                : "hover:bg-muted",
            )}
          >
            <span className="block truncate font-medium">{conversation.title}</span>
            <span
              className={cn(
                "block truncate text-xs",
                conversation.id !== currentId && "text-muted-foreground",
              )}
            >
              {showAgent && `${conversation.agent_name} · `}
              {date(conversation.last_message_at)} · {conversation.message_count} mensagens
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
