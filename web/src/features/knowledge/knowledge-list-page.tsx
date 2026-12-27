"use client";

import { ChevronRight, Folder, Plus } from "lucide-react";
import Link from "next/link";
import { useTranslation } from "react-i18next";

import { type KnowledgeBaseResponse, useApiErrorText } from "@/shared/api";
import {
  PendingDestination,
  CatalogToolbar,
  NoResults,
  useCatalog,
  cx,
  FormError,
  Skeleton,
  PageHeader,
} from "@/shared/ui";

import { ConnectExternalDialog } from "./connect-external-dialog";
import { useKnowledgeBases } from "./knowledge-queries";

/** Every knowledge base of the workspace as a divided list, with the ways to add one. */
export function KnowledgeListPage() {
  const { t } = useTranslation();
  const errorText = useApiErrorText();
  const bases = useKnowledgeBases();

  return (
    <>
      <PageHeader
        title={t("knowledge.title")}
        actions={
          <>
            <Link
              href="/knowledge/external"
              className="inline-flex h-9 items-center rounded-control px-2.5 text-sm font-medium text-muted transition-colors hover-fill hover:text-foreground"
            >
              {t("knowledge.external.manage")}
            </Link>
            <ConnectExternalDialog />
            <Link
              href="/knowledge/create"
              className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-control bg-primary px-3.5 text-sm font-medium whitespace-nowrap text-primary-foreground transition-[filter] hover-solid"
            >
              <Plus size={15} aria-hidden="true" />
              {t("knowledge.create")}
            </Link>
          </>
        }
      />
      <FormError>{bases.isError ? errorText(bases.error) : null}</FormError>

      {bases.data?.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-panel border border-dashed border-border bg-surface px-4 py-10 text-center">
          <p className="text-sm font-medium">{t("knowledge.create")}</p>
          <p className="text-xs text-muted">{t("knowledge.createHint")}</p>
          <Link
            href="/knowledge/create"
            className="mt-2 inline-flex h-8 items-center gap-1.5 rounded-control bg-primary px-3 text-xs font-medium text-primary-foreground hover-solid"
          >
            <Plus size={14} aria-hidden="true" />
            {t("knowledge.create")}
          </Link>
        </div>
      ) : null}
      {bases.data?.length || (!bases.data && !bases.isError) ? (
        <KnowledgeCatalog bases={bases.data ?? []} loading={!bases.data} />
      ) : null}
    </>
  );
}

function KnowledgeCatalog({
  bases,
  loading = false,
}: {
  bases: KnowledgeBaseResponse[];
  loading?: boolean;
}) {
  const { t } = useTranslation();
  const catalog = useCatalog();
  const modes = ["hybrid", "full_text", "external"] as const;
  const visible = bases.filter((kb) =>
    catalog.matches(kb.search_mode, kb.name + " " + (kb.description ?? "")),
  );
  return (
    <>
      <CatalogToolbar
        catalog={catalog}
        loading={loading}
        search={t("catalog.searchBases")}
        filters={[
          { value: "all", label: t("catalog.all"), count: bases.length },
          ...modes.map((value) => ({
            value,
            label: t(`catalog.${value}`),
            count: bases.filter((kb) => kb.search_mode === value).length,
          })),
        ]}
      />
      {loading || visible.length ? (
        <div className="divide-y divide-border overflow-hidden rounded-xl border border-border bg-surface shadow-xs">
          <div className="hidden grid-cols-[1fr_22%_18%_1rem] gap-3 bg-foreground/3 px-5 py-3 text-xs font-medium text-muted lg:grid">
            <span>{t("catalog.base")}</span>
            <span>{t("catalog.mode")}</span>
            <span>{t("catalog.docs")}</span>
          </div>
          {loading && <KnowledgePlaceholders />}
          {visible.map((kb) => (
            <KnowledgeBaseRow key={kb.id} kb={kb} />
          ))}
        </div>
      ) : (
        <NoResults reset={catalog.reset} />
      )}
    </>
  );
}

function KnowledgeBaseRow({ kb }: { kb: KnowledgeBaseResponse }) {
  const { t } = useTranslation();
  const colors = { hybrid: "text-primary", full_text: "text-success", external: "text-warning" };
  return (
    <Link
      href={`/knowledge/${kb.id}`}
      className="grid grid-cols-[1fr_auto_1rem] items-center gap-3 px-4 py-4 transition-colors hover-fill motion-reduce:transition-none lg:grid-cols-[1fr_22%_18%_1rem] lg:p-5"
    >
      <div className="col-span-full flex min-w-0 items-center gap-3 lg:col-span-1">
        <Folder size={25} className={cx("shrink-0 fill-current/10", colors[kb.search_mode])} />
        <div className="min-w-0">
          <h2 className="text-[15px] font-semibold tracking-tight wrap-anywhere">{kb.name}</h2>
          {kb.description && (
            <p className="mt-0.5 line-clamp-2 text-[13px] text-muted wrap-anywhere">
              {kb.description}
            </p>
          )}
        </div>
      </div>
      <span className="pl-9 text-xs text-muted lg:pl-0 lg:text-[13px]">
        {t(`knowledge.searchModes.${kb.search_mode}`)}
      </span>
      <span className="text-xs tabular-nums lg:text-[13px]">
        {kb.external ? "—" : t("knowledge.documentCount", { count: kb.document_count })}
      </span>
      <ChevronRight size={16} className="text-muted" />
      <PendingDestination />
    </Link>
  );
}

function KnowledgePlaceholders() {
  const { t } = useTranslation();
  return (
    <div
      className="skeleton-reveal divide-y divide-border"
      role="status"
      aria-label={t("common.loading")}
    >
      {[0, 1, 2].map((i) => (
        <div
          key={i}
          className="grid grid-cols-[1fr_auto_1rem] items-center gap-3 px-4 py-4 lg:grid-cols-[1fr_22%_18%_1rem] lg:p-5"
        >
          <div className="col-span-full flex h-11 items-center gap-3 lg:col-span-1">
            <Skeleton className="size-6 shrink-0" />
            <div className="flex flex-1 flex-col gap-2">
              <Skeleton className={i === 1 ? "h-3.5 w-1/2" : "h-3.5 w-3/5"} />
              <Skeleton className="h-2.5 w-2/5" />
            </div>
          </div>
          <Skeleton className="ml-9 h-3 w-20 lg:ml-0" />
          <Skeleton className="h-3 w-14" />
        </div>
      ))}
    </div>
  );
}
