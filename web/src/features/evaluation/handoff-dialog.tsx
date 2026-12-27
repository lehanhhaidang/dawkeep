"use client";

import { useState } from "react";
import { useTranslation } from "react-i18next";

import {
  type EvaluationDetailResponse,
  type HandoffBody,
  type HandoffFileResponse,
  useApiErrorText,
} from "@/shared/api";
import { saveBlob } from "@/shared/save-blob";
import {
  Button,
  CheckboxField,
  DialogClose,
  DialogContent,
  DialogRoot,
  DialogTrigger,
  Disclosure,
  FormError,
  SelectField,
  TextareaField,
} from "@/shared/ui";

import { useDownloadHandoff, usePreviewHandoff } from "./evaluation-queries";
import { VARIANT_NAMES } from "./evaluation-style";

const MAX_TEXT = 20_000;
const TEXTS = ["problem", "rejected", "needs"] as const;

/** Makes a package that explains one approach to whoever builds the real product. It is read before it is saved. */
export function HandoffDialog({ evaluation }: { evaluation: EvaluationDetailResponse }) {
  const { t } = useTranslation();
  return (
    <DialogRoot>
      <DialogTrigger render={<Button variant="secondary">{t("evaluation.handoff.open")}</Button>} />
      <DialogContent
        size="xl"
        title={t("evaluation.handoff.title")}
        description={t("evaluation.handoff.hint")}
      >
        <HandoffForm evaluation={evaluation} />
      </DialogContent>
    </DialogRoot>
  );
}

function HandoffForm({ evaluation }: { evaluation: EvaluationDetailResponse }) {
  const { t } = useTranslation();
  const errorText = useApiErrorText();
  const preview = usePreviewHandoff();
  const download = useDownloadHandoff();
  const [wanted, setWanted] = useState<HandoffBody>({ variant: 0 });
  const error = preview.error ?? download.error;
  const request = { path: { evaluation_id: evaluation.id }, body: wanted };
  /** What was read has to be what is saved, so a change asks for a new preview. */
  const change = (values: Partial<HandoffBody>) => {
    setWanted({ ...wanted, ...values });
    preview.reset();
    download.reset();
  };
  return (
    <div className="flex flex-col gap-4">
      {evaluation.variants.length > 1 ? (
        <SelectField
          label={t("evaluation.handoff.variant")}
          value={String(wanted.variant)}
          onValueChange={(variant) => change({ variant: Number(variant) })}
          options={evaluation.variants.map(({ approach }, index) => ({
            value: String(index),
            label: `${VARIANT_NAMES[index]} · ${approach.name}`,
          }))}
        />
      ) : null}
      {TEXTS.filter((name) => name !== "rejected" || evaluation.variants.length > 1).map((name) => (
        <TextareaField
          key={name}
          label={t(`evaluation.handoff.${name}`)}
          description={t(`evaluation.handoff.${name}Hint`)}
          maxLength={MAX_TEXT}
          value={wanted[name] ?? ""}
          onChange={(event) => change({ [name]: event.target.value })}
        />
      ))}
      <div className="flex flex-col gap-1">
        <CheckboxField
          label={t("evaluation.handoff.questions")}
          checked={wanted.with_questions ?? false}
          onCheckedChange={(checked) => change({ with_questions: checked })}
        />
        <p className="text-xs text-muted">{t("evaluation.handoff.questionsHint")}</p>
      </div>
      <FormError>{error ? errorText(error) : null}</FormError>
      {preview.data ? <Files files={preview.data} /> : null}
      <div className="flex flex-wrap justify-end gap-2">
        <DialogClose render={<Button variant="secondary">{t("common.close")}</Button>} />
        {preview.data ? (
          <Button
            disabled={download.isPending}
            onClick={() =>
              download.mutate(request, { onSuccess: (data) => saveBlob(data, "handoff.zip") })
            }
          >
            {t("evaluation.handoff.download")}
          </Button>
        ) : (
          <Button disabled={preview.isPending} onClick={() => preview.mutate(request)}>
            {t("evaluation.handoff.preview")}
          </Button>
        )}
      </div>
    </div>
  );
}

function Files({ files }: { files: HandoffFileResponse[] }) {
  const { t } = useTranslation();
  return (
    <section
      aria-label={t("evaluation.handoff.files")}
      className="flex min-w-0 flex-col gap-3 rounded-lg border border-border p-4"
    >
      <p role="note" className="text-sm">
        {t("evaluation.handoff.warning")}
      </p>
      {files.map((file) => (
        <Disclosure key={file.path} variant="inline" title={file.path}>
          <pre className="max-h-96 overflow-y-auto rounded-md bg-background p-3 text-xs whitespace-pre-wrap wrap-anywhere">
            {file.content}
          </pre>
        </Disclosure>
      ))}
    </section>
  );
}
