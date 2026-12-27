"use client";

import { useTranslation } from "react-i18next";

import type { ApproachResponse } from "@/shared/api";

/** What a variant is made of besides its name: the model of an agent, or the version of a workflow. */
export function useApproachDetail() {
  const { t } = useTranslation();
  return (approach: ApproachResponse) => {
    if (approach.kind === "agent") return approach.model?.model ?? "";
    if (approach.kind === "knowledge") {
      return t("evaluation.searchDetail", {
        method: t(`evaluation.new.methods.${approach.method ?? "hybrid"}`),
        count: approach.top_k ?? 0,
      });
    }
    return approach.version === null
      ? t("evaluation.draftVersion")
      : t("workflows.version", { version: approach.version });
  };
}

/** The names of what is asked, each once. */
export function approachNames(approaches: readonly ApproachResponse[]): string {
  return [...new Set(approaches.map((approach) => approach.name))].join(" / ");
}
