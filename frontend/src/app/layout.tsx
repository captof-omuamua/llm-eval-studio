import type { Metadata } from "next";
import "@fontsource-variable/inter";
import "./globals.css";
import { Nav } from "@/components/Nav";

export const metadata: Metadata = {
  title: "llm-eval-studio",
  description: "Run prompt × model evals, inspect traces, diff runs.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="flex min-h-full flex-col">
        <Nav />
        <main className="mx-auto w-full max-w-[1280px] flex-1 px-4 py-6 sm:px-6">{children}</main>
        <footer className="border-t border-line py-3 text-center text-[11px] text-slate">llm-eval-studio</footer>
      </body>
    </html>
  );
}
