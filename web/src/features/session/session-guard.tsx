"use client";

import { hashKey, useQueryClient } from "@tanstack/react-query";
import { redirect } from "next/navigation";
import { createContext, use, useEffect, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

import {
  apiErrorCode,
  getMeQueryKey,
  INVALID_SESSION,
  type MeResponse,
  useApiErrorText,
} from "@/shared/api";
import { Button } from "@/shared/ui";

import { useMe, useSetupStatus } from "./session-queries";

const MEMBER = "member";

const CurrentAdmin = createContext<MeResponse | null>(null);

/** The signed-in admin. Only valid below `SessionGuard`. */
export function useCurrentAdmin(): MeResponse {
  const admin = use(CurrentAdmin);
  if (!admin) throw new Error("useCurrentAdmin must be used below SessionGuard");
  return admin;
}

/**
 * Renders its children only for a signed-in admin. Sends the browser to setup
 * while the instance has no owner, and to sign-in without a valid session.
 */
export function SessionGuard({ children }: { children: ReactNode }) {
  const setup = useSetupStatus();
  const me = useMe();
  useSessionExpiry();

  if (setup.data?.done === false) redirect("/setup");
  if (me.isError && apiErrorCode(me.error) === INVALID_SESSION) redirect("/sign-in");
  if (me.isError) return <GuardError error={me.error} onRetry={() => void me.refetch()} />;
  if (!me.data) return <GuardLoading />;
  // Members only chat on private standalone pages; the Admin UI is not theirs (spec P2-07).
  if (me.data.role === MEMBER) redirect("/my-chats");
  return <CurrentAdmin value={me.data}>{children}</CurrentAdmin>;
}

/**
 * When any request reports an expired session (the transport already tried to
 * refresh it), re-check the session so the guard can send the admin to sign-in.
 */
function useSessionExpiry() {
  const queryClient = useQueryClient();
  useEffect(() => {
    const recheck = (error: unknown) => {
      if (apiErrorCode(error) !== INVALID_SESSION) return;
      void queryClient.invalidateQueries({ queryKey: getMeQueryKey() });
    };
    const stopQueries = queryClient.getQueryCache().subscribe((event) => {
      const fromMe = event.query.queryHash === hashKey(getMeQueryKey());
      if (event.type === "updated" && event.action.type === "error" && !fromMe) {
        recheck(event.action.error);
      }
    });
    const stopMutations = queryClient.getMutationCache().subscribe((event) => {
      if (event.type === "updated" && event.action.type === "error") recheck(event.action.error);
    });
    return () => {
      stopQueries();
      stopMutations();
    };
  }, [queryClient]);
}

function GuardLoading() {
  const { t } = useTranslation();
  return (
    <div className="route-progress" data-loading role="status" aria-label={t("common.loading")} />
  );
}

function GuardError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const { t } = useTranslation();
  const errorText = useApiErrorText();
  return (
    <div role="alert" className="flex flex-col items-start gap-3 p-8">
      <p className="text-sm">{errorText(error)}</p>
      <Button variant="secondary" onClick={onRetry}>
        {t("common.retry")}
      </Button>
    </div>
  );
}
