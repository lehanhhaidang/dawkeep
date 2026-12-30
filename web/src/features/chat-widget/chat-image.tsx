"use client";

import { useQuery } from "@tanstack/react-query";
import { ImageOff } from "lucide-react";
import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";

import {
  getChatImage,
  getDocumentSettings,
  getImageSettings,
  type SentImageResponse,
  widgetClient,
} from "@/shared/api";
import { cx } from "@/shared/ui";

import type { ChatAuth } from "./use-chat-stream";
import { withTokenRetry } from "./use-conversation-history";

/** Whether this chat takes images. Until that is known, and when it cannot be read, it does not. */
export function useImageSettings(auth: ChatAuth, scopeKey: string) {
  const { data } = useQuery({
    queryKey: ["widget", "image-settings", scopeKey],
    queryFn: () =>
      withTokenRetry(auth, (token) => getImageSettings({ client: widgetClient, auth: token })),
    enabled: Boolean(auth.token()),
  });
  return data?.enabled ? data : undefined;
}

/** Whether this chat takes files for the agent to read, on the same terms. */
export function useDocumentSettings(auth: ChatAuth, scopeKey: string) {
  const { data } = useQuery({
    queryKey: ["widget", "document-settings", scopeKey],
    queryFn: () =>
      withTokenRetry(auth, (token) => getDocumentSettings({ client: widgetClient, auth: token })),
    enabled: Boolean(auth.token()),
  });
  return data?.enabled ? data : undefined;
}

/** Shows bytes this page holds, and lets go of them when it no longer does. */
export function BlobImage({
  blob,
  alt,
  className,
}: {
  blob: Blob;
  alt: string;
  className?: string;
}) {
  const image = useRef<HTMLImageElement>(null);
  useEffect(() => {
    const url = URL.createObjectURL(blob);
    if (image.current) image.current.src = url;
    return () => URL.revokeObjectURL(url);
  }, [blob]);
  // eslint-disable-next-line @next/next/no-img-element -- a blob URL cannot go through the image optimizer
  return <img ref={image} alt={alt} className={className} />;
}

/** An image of a message. It needs the visitor's token, so the browser cannot load it by address. */
export function SentImage({ image, auth }: { image: SentImageResponse; auth: ChatAuth }) {
  const { t } = useTranslation();
  const { data, isError } = useQuery({
    queryKey: ["widget", "image", image.id],
    queryFn: async () =>
      (await withTokenRetry(auth, (token) =>
        getChatImage({
          client: widgetClient,
          auth: token,
          path: { image_id: image.id },
          parseAs: "blob",
          responseValidator: undefined,
        }),
      )) as unknown as Blob,
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });
  if (data) {
    return (
      <BlobImage
        blob={data}
        alt={image.name}
        className="max-h-48 max-w-full rounded-xl border border-border object-contain"
      />
    );
  }
  return (
    <span
      title={image.name}
      className={cx(
        "flex size-20 items-center justify-center rounded-xl border border-border bg-background text-muted",
        !isError && "motion-safe:animate-pulse",
      )}
    >
      <span className="sr-only">
        {isError ? t("widget.images.gone", { name: image.name }) : image.name}
      </span>
      {isError ? <ImageOff size={16} aria-hidden="true" /> : null}
    </span>
  );
}
