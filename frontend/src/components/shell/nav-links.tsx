"use client";

import { ActivityIcon, BotIcon, MessagesSquareIcon } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";

const LINKS = [
  { href: "/", label: "Agentes", icon: BotIcon, pages: /^\/$|^\/agents(?!\/[^/]+\/chat$)/ },
  {
    href: "/conversations",
    label: "Conversas",
    icon: MessagesSquareIcon,
    // Talking to an agent belongs here, even though the address starts with /agents
    pages: /^\/conversations|^\/agents\/[^/]+\/chat$/,
  },
  { href: "/status", label: "Status", icon: ActivityIcon, pages: /^\/status/ },
];

export function NavLinks() {
  return <Links pathname={usePathname()} />;
}

export function NavLinksFallback() {
  return <Links pathname={null} />;
}

function Links({ pathname }: { pathname: string | null }) {
  return (
    <nav aria-label="Principal" className="flex gap-1 md:flex-col">
      {LINKS.map(({ href, label, icon: Icon, pages }) => {
        const active = pathname !== null && pages.test(pathname);
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm",
              active
                ? "bg-accent font-medium text-accent-foreground"
                : "text-muted-foreground hover:bg-muted hover:text-foreground",
            )}
          >
            {/* On a phone the names alone already fill the bar */}
            <Icon className="hidden size-4 sm:block" aria-hidden />
            {label}
          </Link>
        );
      })}
    </nav>
  );
}
