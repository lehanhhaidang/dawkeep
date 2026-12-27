"use client";

import { useTranslation } from "react-i18next";

export const ANSWER = "$answer";
const TOOLS = "$tools";

/** A step as people know it: by its title in the workflow, or what it stands for in an agent. */
export function useStepName() {
  const { t } = useTranslation();
  return ({ key, name }: { key: string; name?: string }) => {
    if (key === ANSWER) return t("evaluation.board.answer");
    if (key === TOOLS) return t("evaluation.board.tools");
    return name || key;
  };
}
