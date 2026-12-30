"use client";

import { useRef, useState } from "react";

import {
  apiErrorCode,
  discardChatDocument,
  discardChatImage,
  type DocumentSettingsResponse,
  type ImageSettingsResponse,
  uploadChatDocument,
  uploadChatImage,
  widgetClient,
} from "@/shared/api";

import type { ChatAuth } from "./use-chat-stream";
import { withTokenRetry } from "./use-conversation-history";

const BYTES_PER_MB = 1024 * 1024;
export const IMAGE_TYPES = ["image/jpeg", "image/png", "image/gif", "image/webp"];

export type ImageLimits = Pick<ImageSettingsResponse, "max_images" | "max_mb">;

export type DocumentLimits = Pick<
  DocumentSettingsResponse,
  "max_documents" | "max_mb" | "extensions"
>;

/** Something sent with a message, by its id. */
export type Sent = { id: string; name: string };

/** An image or a file chosen for the next message. It has an id once the upload ended. */
export type Draft = { key: string; name: string; file?: File; id?: string };

/** What the drafts of one kind may be, and where they go. */
type Kind = {
  max: number;
  maxMb: number;
  accepts: (file: File) => boolean;
  /** Why a draft was not added, in the words of the API. */
  problems: { count: string; size: string; type: string };
  upload: (token: string | undefined, file: File) => ReturnType<typeof uploadChatImage>;
  discard: (token: string | undefined, id: string) => Promise<unknown>;
};

/** What is chosen for the message being written: each is uploaded when chosen and sent by its id. */
function useDrafts(auth: ChatAuth | undefined, kind: Kind | undefined) {
  const [drafts, setDrafts] = useState<Draft[]>([]);
  /** A code of the API, or one of the checks made here first. */
  const [problem, setProblem] = useState<string | null>(null);
  /** Drafts removed while they were still uploading. */
  const dropped = useRef(new Set<string>());

  async function discard(id: string) {
    if (!auth || !kind) return;
    // What cannot be removed now is deleted by the server after a day.
    await kind.discard(auth.token(), id).catch(() => null);
  }

  async function upload(draft: Draft & { file: File }) {
    if (!auth || !kind) return;
    try {
      const { id } = await withTokenRetry(auth, (token) => kind.upload(token, draft.file));
      if (dropped.current.delete(draft.key)) void discard(id);
      else setDrafts((now) => now.map((d) => (d.key === draft.key ? { ...d, id } : d)));
    } catch (error) {
      if (dropped.current.delete(draft.key)) return;
      setDrafts((now) => now.filter((d) => d.key !== draft.key));
      setProblem(apiErrorCode(error) ?? "unknown");
    }
  }

  function add(files: File[]) {
    if (!kind || !files.length) return;
    const readable = files.filter((file) => kind.accepts(file));
    const small = readable.filter((file) => file.size <= kind.maxMb * BYTES_PER_MB);
    const taken = small.slice(0, Math.max(0, kind.max - drafts.length));
    if (readable.length < files.length) setProblem(kind.problems.type);
    else if (small.length < readable.length) setProblem(kind.problems.size);
    else setProblem(taken.length < small.length ? kind.problems.count : null);
    const added = taken.map((file) => ({ key: crypto.randomUUID(), name: file.name, file }));
    setDrafts((now) => [...now, ...added]);
    for (const draft of added) void upload(draft);
  }

  function remove(draft: Draft) {
    setProblem(null);
    setDrafts((now) => now.filter((d) => d.key !== draft.key));
    if (draft.id) void discard(draft.id);
    else dropped.current.add(draft.key);
  }

  /** What was uploaded, which now belongs to the message being sent. */
  function take(): Sent[] {
    const sent = drafts.flatMap(({ id, name }) => (id ? [{ id, name }] : []));
    setDrafts([]);
    setProblem(null);
    return sent;
  }

  /** Puts back what came with a message that was not accepted. */
  function restore(sent: Sent[]) {
    setDrafts(sent.map((item) => ({ key: item.id, ...item })));
  }

  const uploading = drafts.some((draft) => !draft.id);
  return { drafts, problem, uploading, add, remove, take, restore };
}

export type Drafts = ReturnType<typeof useDrafts>;

/** The images of the message being written. */
export function useImageDrafts(auth: ChatAuth | undefined, limits: ImageLimits | undefined) {
  return useDrafts(
    auth,
    limits && {
      max: limits.max_images,
      maxMb: limits.max_mb,
      accepts: (file) => IMAGE_TYPES.includes(file.type),
      problems: {
        count: "too_many_images",
        size: "image_too_large",
        type: "image_type_not_allowed",
      },
      // The generated validator takes the file for a text.
      upload: (token, file) =>
        uploadChatImage({
          client: widgetClient,
          auth: token,
          body: { file },
          requestValidator: undefined,
        }),
      discard: (token, id) =>
        discardChatImage({
          client: widgetClient,
          auth: token,
          path: { image_id: id },
        }),
    },
  );
}

/** By the name, because browsers give many of these files no type. */
function endsWith(name: string, extensions: string[]) {
  return extensions.includes(name.split(".").at(-1)?.toLowerCase() ?? "");
}

/** The files to read of the message being written. */
export function useDocumentDrafts(auth: ChatAuth | undefined, limits: DocumentLimits | undefined) {
  return useDrafts(
    auth,
    limits && {
      max: limits.max_documents,
      maxMb: limits.max_mb,
      accepts: (file) => endsWith(file.name, limits.extensions),
      problems: {
        count: "too_many_documents",
        size: "document_too_large",
        type: "document_type_not_allowed",
      },
      upload: (token, file) =>
        uploadChatDocument({
          client: widgetClient,
          auth: token,
          body: { file },
          requestValidator: undefined,
        }),
      discard: (token, id) =>
        discardChatDocument({
          client: widgetClient,
          auth: token,
          path: { document_id: id },
        }),
    },
  );
}
