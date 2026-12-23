"use client";

import { ActivityIcon, BotIcon } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";

const LINKS = [
  { href: "/", label: "Agentes", icon: BotIcon, sections: ["/agents"] },
  { href: "/status", label: "Status", icon: ActivityIcon, sections: ["/status"] },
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
      {LINKS.map(({ href, label, icon: Icon, sections }) => {
        const active =
          pathname === href || sections.some((section) => pathname?.startsWith(section));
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
            <Icon className="size-4" aria-hidden />
            {label}
          </Link>
        );
      })}
    </nav>
  );
}
