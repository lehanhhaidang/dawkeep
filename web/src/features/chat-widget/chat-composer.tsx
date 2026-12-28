"use client";

import { ArrowUp, ImagePlus, Loader2, Square } from "lucide-react";
import {
  type ClipboardEvent,
  type FormEvent,
  type KeyboardEvent,
  useId,
  useRef,
  useState,
} from "react";
import { useTranslation } from "react-i18next";

import type { SentImageResponse } from "@/shared/api";
import { cx } from "@/shared/ui";

import { MAX_QUESTION_LENGTH } from "./chat-constants";
import type { ChatRefusal } from "./chat-reducer";
import { ImageDrafts } from "./image-drafts";
import type { ChatAuth } from "./use-chat-stream";
import { IMAGE_TYPES, type ImageLimits, useImageDrafts } from "./use-image-drafts";

type ComposerProps = {
  busy: boolean;
  /** A run is streaming and can be stopped. */
  canStop: boolean;
  onAsk: (query: string, images: SentImageResponse[]) => void;
  onStop: () => void;
  /** The last question the API refused (429): shown as a notice, and put back in the box. */
  refusal?: ChatRefusal | null;
  /** Set when the agent takes images. */
  images?: { auth: ChatAuth; limits: ImageLimits };
};

/** Unified rounded composer: Enter sends, Shift+Enter adds a line; Stop while an answer streams. */
export function ChatComposer({ busy, canStop, onAsk, onStop, refusal, images }: ComposerProps) {
  const { t } = useTranslation();
  const id = useId();
  const [draft, setDraft] = useState("");
  const [restoredId, setRestoredId] = useState<string | null>(null);
  const chooser = useRef<HTMLInputElement>(null);
  const pictures = useImageDrafts(images?.auth, images?.limits);
  const query = draft.trim();
  const ready = Boolean(query) && !pictures.uploading;

  if (refusal && refusal.id !== restoredId) {
    setRestoredId(refusal.id);
    if (!draft) setDraft(refusal.query);
    if (!pictures.drafts.length) pictures.restore(refusal.images);
  }

  function send(event?: FormEvent) {
    event?.preventDefault();
    if (!ready || busy) return;
    onAsk(query, pictures.take());
    setDraft("");
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) send(event);
  }

  /** A pasted picture is added; pasted text goes into the box as usual. */
  function onPaste(event: ClipboardEvent<HTMLTextAreaElement>) {
    const files = Array.from(event.clipboardData.files);
    if (!images || !files.length) return;
    event.preventDefault();
    pictures.add(files);
  }

  return (
    <div className="shrink-0 px-3 pt-1.5 pb-3">
      {refusal ? (
        <p role="status" className="px-1 pb-2 text-xs text-muted">
          {refusal.code === "too_many_active_runs"
            ? t("widget.refused.busy")
            : t("widget.refused.rateLimited", { count: refusal.retryAfterSeconds })}
        </p>
      ) : null}
      {images ? (
        <ImageDrafts
          drafts={pictures.drafts}
          problem={pictures.problem}
          limits={images.limits}
          onRemove={pictures.remove}
        />
      ) : null}
      <form
        onSubmit={send}
        className={cx(
          "flex min-w-0 items-end gap-2 rounded-2xl border border-border bg-surface p-2 pl-3.5",
          "shadow-sm transition-[border-color,box-shadow] duration-150",
          "focus-within:border-primary focus-within:shadow-[0_0_0_3px_color-mix(in_oklch,var(--color-primary)_16%,transparent)]",
        )}
      >
        <label htmlFor={id} className="sr-only">
          {t("widget.question")}
        </label>
        {images ? (
          <>
            <button
              type="button"
              aria-label={t("widget.images.add")}
              title={t("widget.images.add")}
              disabled={pictures.drafts.length >= images.limits.max_images}
              onClick={() => chooser.current?.click()}
              className={cx(
                "-ml-1.5 flex size-9 shrink-0 cursor-pointer items-center justify-center rounded-xl text-muted hover-fill",
                "enabled:hover:text-foreground disabled:cursor-not-allowed disabled:opacity-40",
              )}
            >
              <ImagePlus size={17} aria-hidden="true" />
            </button>
            <input
              ref={chooser}
              type="file"
              hidden
              multiple
              accept={IMAGE_TYPES.join(",")}
              onChange={(event) => {
                const files = Array.from(event.target.files ?? []);
                event.target.value = "";
                pictures.add(files);
              }}
            />
          </>
        ) : null}
        <textarea
          id={id}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={onKeyDown}
          onPaste={onPaste}
          rows={1}
          maxLength={MAX_QUESTION_LENGTH}
          placeholder={t("widget.placeholder")}
          className="max-h-28 min-h-9 min-w-0 flex-1 resize-none bg-transparent py-1 text-sm leading-5 placeholder:text-muted focus:outline-none"
        />
        {busy ? (
          <button
            type="button"
            aria-label={t("widget.stop")}
            title={t("widget.stop")}
            disabled={!canStop}
            onClick={onStop}
            className={cx(
              "flex size-9 shrink-0 cursor-pointer items-center justify-center rounded-xl border border-border bg-background text-foreground",
              "transition-[scale,background-color] duration-150 hover-fill motion-safe:enabled:active:scale-95",
              "disabled:cursor-not-allowed disabled:opacity-50 motion-reduce:transition-none",
            )}
          >
            <ReplyActivityIcon canStop={canStop} />
          </button>
        ) : (
          <button
            type="submit"
            aria-label={t("widget.send")}
            title={t("widget.send")}
            disabled={!ready}
            className={cx(
              "flex size-9 shrink-0 cursor-pointer items-center justify-center rounded-xl bg-primary text-primary-foreground",
              "shadow-[inset_0_1px_0_rgb(255_255_255/0.22),0_1px_2px_rgb(0_0_0/0.2)]",
              "transition-[scale,filter,opacity] duration-150 hover-solid motion-safe:enabled:active:scale-95",
              "disabled:cursor-not-allowed disabled:opacity-40 motion-reduce:transition-none",
            )}
          >
            <ArrowUp size={16} strokeWidth={2.2} aria-hidden="true" />
          </button>
        )}
      </form>
    </div>
  );
}

/** Visual indicator on the Stop button while the assistant is preparing or streaming a reply. */
function ReplyActivityIcon({ canStop }: { canStop: boolean }) {
  if (!canStop) {
    return (
      <Loader2
        size={14}
        aria-hidden="true"
        className="shrink-0 animate-spin text-muted motion-reduce:animate-none"
      />
    );
  }
  return (
    <span
      className="relative flex size-3.5 shrink-0 items-center justify-center"
      aria-hidden="true"
    >
      <span className="absolute inset-0 animate-ping rounded-full bg-primary/30 motion-reduce:animate-none" />
      <Square size={10} fill="currentColor" strokeWidth={0} className="relative" />
    </span>
  );
}
