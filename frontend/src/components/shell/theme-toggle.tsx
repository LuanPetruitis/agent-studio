"use client";

import { MoonIcon, SunIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { toggleTheme } from "@/lib/theme";

export function ThemeToggle() {
  return (
    <Button variant="ghost" size="icon" aria-label="Trocar tema claro e escuro" onClick={toggleTheme}>
      {/* CSS picks the icon: the server does not know the theme */}
      <MoonIcon className="dark:hidden" />
      <SunIcon className="hidden dark:block" />
    </Button>
  );
}
