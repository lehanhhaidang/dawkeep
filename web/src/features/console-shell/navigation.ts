import {
  BookOpen,
  Cable,
  FlaskConical,
  LayoutGrid,
  ScrollText,
  Settings,
  ShieldCheck,
  Workflow,
  Wrench,
} from "lucide-react";
import { ROUTES } from "@/shared/routes";

/** The sidebar, grouped by what the workspace holds (spec P4-04, item 2). */
export const NAV_GROUPS = [
  {
    label: "nav.groups.build",
    items: [
      { href: ROUTES.agents, label: "nav.apps", icon: LayoutGrid },
      { href: ROUTES.workflows, label: "nav.workflows", icon: Workflow },
      { href: ROUTES.knowledge, label: "nav.knowledge", icon: BookOpen },
      { href: ROUTES.tools, label: "nav.tools", icon: Wrench },
      { href: ROUTES.connections, label: "nav.connections", icon: Cable },
    ],
  },
  {
    label: "nav.groups.operate",
    items: [
      { href: ROUTES.evaluations, label: "nav.evaluation", icon: FlaskConical },
      { href: ROUTES.approvals, label: "nav.approvals", icon: ShieldCheck },
      { href: ROUTES.auditLog, label: "nav.auditLog", icon: ScrollText },
    ],
  },
  {
    label: "nav.groups.workspace",
    items: [{ href: ROUTES.settings, label: "nav.settings", icon: Settings }],
  },
] as const;

/** Resolve subpages to their workspace section without matching partial names. */
export function sectionFor(pathname: string) {
  for (const group of NAV_GROUPS) {
    const found = group.items.find(
      (item) => pathname === item.href || pathname.startsWith(item.href + "/"),
    );
    if (found) return found.label;
  }
  return undefined;
}
export const TOGGLE_SIDEBAR_KEY = "[";
