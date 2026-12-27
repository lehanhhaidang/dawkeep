"use client";

import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { createContext, type ReactNode, useContext, useState } from "react";
import { createPortal } from "react-dom";

import type { BreadcrumbItem } from "./breadcrumb";

type Slot = { element: HTMLElement | null; attach: (element: HTMLElement | null) => void };
const TrailContext = createContext<Slot>({ element: null, attach: () => undefined });

/** Lets a page add its own place to the breadcrumb of the top bar, so there is only one. */
export function PageTrailProvider({ children }: { children: ReactNode }) {
  const [element, attach] = useState<HTMLElement | null>(null);
  return <TrailContext value={{ element, attach }}>{children}</TrailContext>;
}

/** Where the top bar shows what the page adds. */
export function PageTrailSlot() {
  const { attach } = useContext(TrailContext);
  return <span ref={attach} className="contents" />;
}

/** The places below the section, which the top bar already names. The last one is this page. */
export function PageTrail({ items }: { items: readonly BreadcrumbItem[] }) {
  const { element } = useContext(TrailContext);
  if (!element) return null;
  return createPortal(
    items.map((item, index) => {
      const isLast = index === items.length - 1;
      return (
        <span key={index} data-crumb="" className="inline-flex min-w-0 items-center gap-2 md:gap-3">
          <ChevronRight size={14} aria-hidden="true" className="shrink-0 text-muted" />
          {item.href && !isLast ? (
            <Link
              href={item.href}
              className="max-w-28 truncate text-muted hover:text-foreground md:max-w-56"
            >
              {item.label}
            </Link>
          ) : (
            <span aria-current={isLast ? "page" : undefined} className="truncate">
              {item.label}
            </span>
          )}
        </span>
      );
    }),
    element,
  );
}
