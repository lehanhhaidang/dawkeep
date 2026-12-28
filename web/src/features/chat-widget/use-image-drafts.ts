"use client";

import { useRef, useState } from "react";

import {
  apiErrorCode,
  discardChatImage,
  type ImageSettingsResponse,
  type SentImageResponse,
  uploadChatImage,
  widgetClient,
} from "@/shared/api";

import type { ChatAuth } from "./use-chat-stream";
import { withTokenRetry } from "./use-conversation-history";

const BYTES_PER_MB = 1024 * 1024;
export const IMAGE_TYPES = ["image/jpeg", "image/png", "image/gif", "image/webp"];

export type ImageLimits = Pick<ImageSettingsResponse, "max_images" | "max_mb">;

/** An image chosen for the next message. It has an id once the upload ended. */
export type ImageDraft = { key: string; name: string; file?: File; id?: string };

/** Why an image was not added: a code of the API, or one of the checks made here first. */
export type ImageProblem =
  | "too_many_images"
  | "image_too_large"
  | "image_type_not_allowed"
  | string;

/** The images of the message being written: each is uploaded when chosen and sent by its id. */
export function useImageDrafts(auth: ChatAuth | undefined, limits: ImageLimits | undefined) {
  const [drafts, setDrafts] = useState<ImageDraft[]>([]);
  const [problem, setProblem] = useState<ImageProblem | null>(null);
  /** Images removed while they were still uploading. */
  const dropped = useRef(new Set<string>());

  async function discard(id: string) {
    if (!auth) return;
    // What cannot be removed now is deleted by the server after a day.
    await discardChatImage({
      client: widgetClient,
      auth: auth.token(),
      path: { image_id: id },
    }).catch(() => null);
  }

  async function upload(draft: ImageDraft & { file: File }) {
    if (!auth) return;
    try {
      const { id } = await withTokenRetry(auth, (token) =>
        uploadChatImage({
          client: widgetClient,
          auth: token,
          body: { file: draft.file },
          // The generated validator takes the file for a text.
          requestValidator: undefined,
        }),
      );
      if (dropped.current.delete(draft.key)) void discard(id);
      else setDrafts((now) => now.map((d) => (d.key === draft.key ? { ...d, id } : d)));
    } catch (error) {
      if (dropped.current.delete(draft.key)) return;
      setDrafts((now) => now.filter((d) => d.key !== draft.key));
      setProblem(apiErrorCode(error) ?? "unknown");
    }
  }

  function add(files: File[]) {
    if (!limits || !files.length) return;
    const readable = files.filter((file) => IMAGE_TYPES.includes(file.type));
    const small = readable.filter((file) => file.size <= limits.max_mb * BYTES_PER_MB);
    const taken = small.slice(0, Math.max(0, limits.max_images - drafts.length));
    if (readable.length < files.length) setProblem("image_type_not_allowed");
    else if (small.length < readable.length) setProblem("image_too_large");
    else setProblem(taken.length < small.length ? "too_many_images" : null);
    const added = taken.map((file) => ({ key: crypto.randomUUID(), name: file.name, file }));
    setDrafts((now) => [...now, ...added]);
    for (const draft of added) void upload(draft);
  }

  function remove(draft: ImageDraft) {
    setProblem(null);
    setDrafts((now) => now.filter((d) => d.key !== draft.key));
    if (draft.id) void discard(draft.id);
    else dropped.current.add(draft.key);
  }

  /** The uploaded images, which now belong to the message being sent. */
  function take(): SentImageResponse[] {
    const sent = drafts.flatMap(({ id, name }) => (id ? [{ id, name }] : []));
    setDrafts([]);
    setProblem(null);
    return sent;
  }

  /** Puts the images of a message that was not accepted back. */
  function restore(images: SentImageResponse[]) {
    setDrafts(images.map((image) => ({ key: image.id, ...image })));
  }

  const uploading = drafts.some((draft) => !draft.id);
  return { drafts, problem, uploading, add, remove, take, restore };
}
