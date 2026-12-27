"use client";

import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Field, FieldControl, TextareaField } from "@/shared/ui";

const NAME = "input_name";
const VALUE = "input_value";

/** What a case gives a workflow: one text per field of its Start step. */
export function InputFields({
  columns,
  values,
}: {
  /** Inputs that other cases of the set have. */
  columns: readonly string[];
  values: Readonly<Record<string, string>>;
}) {
  const { t } = useTranslation();
  const [added, setAdded] = useState<number[]>([]);
  return (
    <>
      {columns.map((name) => (
        <div key={name}>
          <input type="hidden" name={NAME} value={name} />
          <TextareaField name={VALUE} label={name} defaultValue={values[name] ?? ""} rows={3} />
        </div>
      ))}
      {added.map((id) => (
        <div key={id} className="grid gap-3 rounded-lg border border-border p-3">
          <Field
            label={t("evaluation.sets.inputName")}
            description={t("evaluation.sets.inputNameHint")}
          >
            <FieldControl name={NAME} maxLength={200} />
          </Field>
          <TextareaField name={VALUE} label={t("evaluation.sets.inputValue")} rows={3} />
        </div>
      ))}
      <div>
        <Button
          type="button"
          size="sm"
          variant="secondary"
          onClick={() => setAdded([...added, added.length])}
        >
          {t("evaluation.sets.addInput")}
        </Button>
      </div>
    </>
  );
}

export function inputsOf(form: FormData): Record<string, string> {
  const values = form.getAll(VALUE).map(String);
  return Object.fromEntries(
    form
      .getAll(NAME)
      .map((name, index) => [String(name).trim(), (values[index] ?? "").trim()] as const)
      .filter(([name, value]) => name !== "" && value !== ""),
  );
}
