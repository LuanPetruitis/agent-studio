"use client";

import { ActivityIcon, BotIcon, MessagesSquareIcon, SettingsIcon } from "lucide-react";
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
  {
    href: "/settings",
    label: "Configurações",
    icon: SettingsIcon,
    pages: /^\/settings/,
    // The longest name: on a phone only the icon fits
    iconOnPhone: true,
  },
];

export function NavLinks() {
  return <Links pathname={usePathname()} />;
}

export function NavLinksFallback() {
  return <Links pathname={null} />;
}

function Links({ pathname }: { pathname: string | null }) {
  return (
    <nav aria-label="Principal" className="flex sm:gap-1 md:flex-col">
      {LINKS.map(({ href, label, icon: Icon, pages, iconOnPhone }) => {
        const active = pathname !== null && pages.test(pathname);
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex items-center gap-2 rounded-lg px-1.5 py-1.5 text-sm sm:px-2",
              active
                ? "bg-accent font-medium text-accent-foreground"
                : "text-muted-foreground hover:bg-muted hover:text-foreground",
            )}
          >
            {/* On a phone the names alone already fill the bar */}
            <Icon className={cn("size-4", !iconOnPhone && "hidden sm:block")} aria-hidden />
            <span className={cn(iconOnPhone && "sr-only sm:not-sr-only")}>{label}</span>
          </Link>
        );
      })}
    </nav>
  );
}
