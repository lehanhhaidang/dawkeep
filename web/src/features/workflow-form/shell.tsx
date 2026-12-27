import type { ReactNode } from "react";

/** The card of a public page. The class names are what the CSS of a workflow's answer page may use. */
export function Shell({ children }: { children: ReactNode }) {
  return (
    <main className="answer-page flex min-h-dvh flex-col motion-safe:animate-tab-in items-center bg-background px-4 py-10 text-foreground sm:py-16">
      <div className="answer-card flex w-full max-w-lg min-w-0 flex-col gap-5 rounded-2xl border border-border bg-surface p-5 shadow-sm sm:p-8">
        {children}
      </div>
    </main>
  );
}
