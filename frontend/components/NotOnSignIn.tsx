"use client";

import { usePathname } from "next/navigation";

/** The menu, the footer and the app-wide tools: on every page except the sign-in form, where they could load nothing. */
export default function NotOnSignIn({ children }: { children: React.ReactNode }) {
  return usePathname() === "/login" ? null : <>{children}</>;
}
