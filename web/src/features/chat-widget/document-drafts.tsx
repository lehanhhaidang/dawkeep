"use client";

import { FileText, Loader2, X } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { DocumentLimits, Draft, Sent } from "./use-image-drafts";

const CHIP =
  "flex max-w-full items-center gap-1.5 rounded-xl border border-border bg-background px-2.5 py-1.5 text-xs";

/** The files of the message being written, above the text box, and why one was not added. */
export function DocumentDrafts({
  drafts,
  problem,
  limits,
  onRemove,
}: {
  drafts: Draft[];
  problem: string | null;
  limits: DocumentLimits;
  onRemove: (draft: Draft) => void;
}) {
  const { t, i18n } = useTranslation();
  const key = `widget.documents.problems.${problem}`;
  const known = problem && i18n.exists(key, { count: limits.max_documents });
  // The code may come from the server, so the key is only known at run time.
  const text = t(
    (known ? key : "widget.documents.problems.unknown") as "widget.documents.problems.unknown",
    {
      count: limits.max_documents,
      size: limits.max_mb,
      types: limits.extensions.join(", "),
    },
  );
  return (
    <>
      {problem ? (
        <p role="alert" className="px-1 pb-2 text-xs text-danger">
          {text}
        </p>
      ) : null}
      {drafts.length ? (
        <ul className="flex flex-wrap gap-2 pb-2" aria-label={t("widget.documents.chosen")}>
          {drafts.map((draft) => (
            <li key={draft.key} className={CHIP}>
              {draft.id ? (
                <FileText size={14} aria-hidden="true" className="shrink-0 text-muted" />
              ) : (
                <span role="status" className="shrink-0">
                  <span className="sr-only">{t("widget.documents.uploading")}</span>
                  <Loader2 size={14} aria-hidden="true" className="motion-safe:animate-spin" />
                </span>
              )}
              <span className="truncate">{draft.name}</span>
              <button
                type="button"
                aria-label={t("widget.documents.remove", { name: draft.name })}
                onClick={() => onRemove(draft)}
                className="flex size-5 shrink-0 cursor-pointer items-center justify-center rounded-full text-muted hover-fill"
              >
                <X size={12} aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </>
  );
}

/** The names of the files sent with a question. */
export function SentDocuments({ documents }: { documents: Sent[] }) {
  return (
    <ul className="flex max-w-[88%] flex-wrap justify-end gap-1.5">
      {documents.map((document) => (
        <li key={document.id} className={CHIP}>
          <FileText size={14} aria-hidden="true" className="shrink-0 text-muted" />
          <span className="truncate">{document.name}</span>
        </li>
      ))}
    </ul>
  );
}
