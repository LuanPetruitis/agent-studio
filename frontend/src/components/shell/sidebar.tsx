import { SparklesIcon } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";

import { NavLinks, NavLinksFallback } from "@/components/shell/nav-links";
import { UserMenu } from "@/components/auth/user-menu";
import { ThemeToggle } from "@/components/shell/theme-toggle";

/** At the side on large screens, at the top on small ones. */
export function Sidebar() {
  return (
    <header className="flex shrink-0 items-center gap-1 border-b bg-sidebar px-2 py-2 sm:gap-2 sm:px-3 md:sticky md:top-0 md:h-dvh md:w-56 md:flex-col md:items-stretch md:gap-6 md:border-r md:border-b-0 md:p-4">
      <Link href="/" className="flex items-center gap-2 rounded-md font-semibold md:px-2">
        <SparklesIcon className="size-5 text-primary" aria-hidden />
        <span className="sr-only md:not-sr-only">Agent Studio</span>
      </Link>
      {/* The current address is unknown while the pages are built */}
      <Suspense fallback={<NavLinksFallback />}>
        <NavLinks />
      </Suspense>
      <div className="ml-auto flex items-center sm:gap-1 md:mt-auto md:ml-0">
        <UserMenu />
        <ThemeToggle />
      </div>
    </header>
  );
}
