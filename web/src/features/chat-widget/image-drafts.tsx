"use client";

import { Loader2, X } from "lucide-react";
import { useTranslation } from "react-i18next";

import { BlobImage } from "./chat-image";
import type { ImageDraft, ImageLimits, ImageProblem } from "./use-image-drafts";

/** The images of the message being written, above the text box, and why one was not added. */
export function ImageDrafts({
  drafts,
  problem,
  limits,
  onRemove,
}: {
  drafts: ImageDraft[];
  problem: ImageProblem | null;
  limits: ImageLimits;
  onRemove: (draft: ImageDraft) => void;
}) {
  const { t, i18n } = useTranslation();
  const key = `widget.images.problems.${problem}`;
  const known = problem && i18n.exists(key, { count: limits.max_images });
  // The code may come from the server, so the key is only known at run time.
  const text = t(
    (known ? key : "widget.images.problems.unknown") as "widget.images.problems.unknown",
    {
      count: limits.max_images,
      size: limits.max_mb,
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
        <ul className="flex flex-wrap gap-2 pb-2" aria-label={t("widget.images.chosen")}>
          {drafts.map((draft) => (
            <li
              key={draft.key}
              className="relative size-16 overflow-hidden rounded-xl border border-border bg-background"
            >
              {draft.file ? (
                <BlobImage blob={draft.file} alt={draft.name} className="size-full object-cover" />
              ) : (
                <span className="block truncate p-1.5 text-[11px] text-muted">{draft.name}</span>
              )}
              {draft.id ? null : (
                <span
                  role="status"
                  className="absolute inset-0 flex items-center justify-center bg-background/60"
                >
                  <span className="sr-only">{t("widget.images.uploading")}</span>
                  <Loader2 size={16} aria-hidden="true" className="motion-safe:animate-spin" />
                </span>
              )}
              <button
                type="button"
                aria-label={t("widget.images.remove", { name: draft.name })}
                onClick={() => onRemove(draft)}
                className="absolute top-0.5 right-0.5 flex size-6 cursor-pointer items-center justify-center rounded-full bg-background text-foreground shadow-sm hover-fill"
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
