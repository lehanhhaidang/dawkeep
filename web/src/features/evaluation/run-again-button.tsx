"use client";

import { useRouter } from "next/navigation";
import { useTranslation } from "react-i18next";

import { apiErrorCode, type EvaluationDetailResponse, useApiErrorText } from "@/shared/api";
import { useFormat } from "@/shared/i18n";
import { ROUTES } from "@/shared/routes";
import {
  Button,
  DialogClose,
  DialogContent,
  DialogRoot,
  DialogTrigger,
  FormError,
} from "@/shared/ui";

import { useRunAgain } from "./evaluation-queries";

/** The same cases with the agent or workflow as it is now, to see what a change did. */
export function RunAgainButton({ evaluation }: { evaluation: EvaluationDetailResponse }) {
  const { t } = useTranslation();
  const errorText = useApiErrorText();
  const format = useFormat();
  const router = useRouter();
  const again = useRunAgain();
  const single = evaluation.variants.length === 1;
  // Steps that write really run again, so the API wants that confirmed.
  const writes = apiErrorCode(again.error) === "confirmation_required";
  return (
    <DialogRoot onOpenChange={() => again.reset()}>
      <DialogTrigger render={<Button>{t("evaluation.again.button")}</Button>} />
      <DialogContent
        title={t("evaluation.again.title")}
        description={t(single ? "evaluation.again.hint" : "evaluation.again.hintCompared")}
      >
        <div className="flex flex-col gap-4">
          <p className="text-sm">
            {t("evaluation.new.costAnswers", { answers: format.number(evaluation.answers) })}
          </p>
          <FormError>{again.isError ? errorText(again.error) : null}</FormError>
          <div className="flex justify-end gap-2">
            <DialogClose render={<Button variant="secondary">{t("common.cancel")}</Button>} />
            <Button
              disabled={again.isPending}
              onClick={() =>
                again.mutate(
                  {
                    path: { evaluation_id: evaluation.id },
                    body: {
                      confirm_actions: writes,
                      first: evaluation.answers / evaluation.variants.length / evaluation.repeats,
                    },
                  },
                  { onSuccess: (started) => router.push(ROUTES.evaluation(started.id)) },
                )
              }
            >
              {t(writes ? "evaluation.again.confirm" : "evaluation.again.start")}
            </Button>
          </div>
        </div>
      </DialogContent>
    </DialogRoot>
  );
}
