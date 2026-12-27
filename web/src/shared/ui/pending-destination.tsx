"use client";
import { useLinkStatus } from "next/link";

/** Next clears this marker on completion or interruption of the link transition. */
export function PendingDestination() {
  const { pending } = useLinkStatus();
  return pending ? <span hidden data-route-pending="" /> : null;
}
