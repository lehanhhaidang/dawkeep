"use client";

import { useMutation } from "@tanstack/react-query";
import { Download, FileText, Loader2 } from "lucide-react";
import { useTranslation } from "react-i18next";

import { type AnswerFile, getChatFile, widgetClient } from "@/shared/api";
import { saveBlob } from "@/shared/save-blob";

import type { ChatAuth } from "./use-chat-stream";
import { withTokenRetry } from "./use-conversation-history";

const KB = 1024;

function sizeOf(bytes: number, language: string): string {
  const [value, unit] = bytes < KB * KB ? [bytes / KB, "kilobyte"] : [bytes / KB / KB, "megabyte"];
  return new Intl.NumberFormat(language, {
    style: "unit",
    unit,
    maximumFractionDigits: 1,
  }).format(Math.max(value, 0.1));
}

/** The files the agent made for an answer, each a button that downloads it. */
export function AnswerFiles({ files, auth }: { files: AnswerFile[]; auth: ChatAuth }) {
  return (
    <ul className="flex max-w-[88%] flex-col gap-1.5">
      {files.map((file) => (
        <li key={file.id}>
          <FileCard file={file} auth={auth} />
        </li>
      ))}
    </ul>
  );
}

/** It needs the visitor's token, so the browser cannot open it by address. */
function FileCard({ file, auth }: { file: AnswerFile; auth: ChatAuth }) {
  const { t, i18n } = useTranslation();
  const download = useMutation({
    mutationFn: async () =>
      (await withTokenRetry(auth, (token) =>
        getChatFile({
          client: widgetClient,
          auth: token,
          path: { file_id: file.id },
          parseAs: "blob",
          responseValidator: undefined,
        }),
      )) as unknown as Blob,
    onSuccess: (data) => saveBlob(data, file.name),
  });
  return (
    <>
      <button
        type="button"
        disabled={download.isPending}
        onClick={() => download.mutate()}
        aria-label={t("widget.files.download", { name: file.name })}
        className="flex max-w-full cursor-pointer items-center gap-2.5 rounded-xl border border-border bg-surface px-3 py-2 text-left text-sm hover-fill"
      >
        <FileText size={18} aria-hidden="true" className="shrink-0 text-muted" />
        <span className="min-w-0">
          <span className="block truncate font-medium">{file.name}</span>
          <span className="block text-xs text-muted">{sizeOf(file.size_bytes, i18n.language)}</span>
        </span>
        {download.isPending ? (
          <Loader2
            size={16}
            aria-hidden="true"
            className="shrink-0 text-muted motion-safe:animate-spin"
          />
        ) : (
          <Download size={16} aria-hidden="true" className="shrink-0 text-muted" />
        )}
      </button>
      {download.isError ? (
        <p role="alert" className="mt-1 text-xs text-danger">
          {t("widget.files.failed")}
        </p>
      ) : null}
    </>
  );
}
