"use client";

import { TextareaField } from "@/shared/ui";

import type { GraphNode } from "./graph";
import { ChoiceSetting } from "./node-fields";
import type { SettingsProps } from "./node-settings";
import { PairsSetting } from "./pairs-setting";
import { initialSchema, PRINTING_CODE, TRANSFORM_DEFAULTS } from "./transform-config";
import { Field, fields, SchemaEditor, useLabel } from "./transform-fields";

/** From version 2 on, a Code step's code returns its items instead of printing one. */
function returnsItems(node: GraphNode) {
  return (node.version ?? 1) > 1;
}

function CodeText({ settings, onChange, hint, issueOf }: SettingsProps & { hint: string }) {
  const label = useLabel();
  return (
    <TextareaField
      label={label("code")}
      description={hint}
      error={issueOf("code").message ?? undefined}
      rows={12}
      spellCheck={false}
      value={String(settings.code ?? "")}
      onChange={(event) => onChange({ ...settings, code: event.target.value })}
    />
  );
}

function CodeFields(props: SettingsProps) {
  const label = useLabel();
  const { settings, onChange } = props;
  const checked = settings.output_schema != null;
  return (
    <>
      <ChoiceSetting
        label={label("mode")}
        value={String(settings.mode)}
        options={[
          { value: "batch", label: label("onceForAll") },
          { value: "item", label: label("onceForEach") },
        ]}
        onChange={(mode) => onChange({ ...settings, mode })}
      />
      <CodeText
        {...props}
        hint={label(settings.mode === "item" ? "itemCodeHint" : "allCodeHint")}
      />
      <PairsSetting
        key={props.node.key}
        label={label("inputs")}
        hint={label("inputsHint")}
        issue={props.issueOf("inputs")}
        nameLabel={label("inputName")}
        valueLabel={label("value")}
        value={settings.inputs}
        variables={props.variables}
        inputKey={`${props.node.key}:${props.path ?? ""}:input`}
        onChange={(inputs) => onChange({ ...settings, inputs })}
      />
      <Field
        name="checkItems"
        kind="flag"
        value={checked}
        set={(on) => {
          const next = { ...settings };
          delete next.output_schema;
          onChange(on ? { ...next, output_schema: initialSchema } : next);
        }}
      />
      {checked ? (
        <SchemaEditor
          value={settings.output_schema}
          // While its text is not JSON, an empty schema keeps the field open and blocks publishing.
          set={(schema) => onChange({ ...settings, output_schema: schema ?? {} })}
        />
      ) : null}
    </>
  );
}

function PrintingCodeFields(props: SettingsProps) {
  const label = useLabel();
  const { settings, onChange } = props;
  return (
    <>
      {fields(settings, onChange)("mode", ["item", "batch"])}
      <CodeText {...props} hint={label("codeHint")} />
      <SchemaEditor
        value={settings.output_schema}
        set={(value) => onChange({ ...settings, output_schema: value })}
      />
    </>
  );
}

export function codeDefaults(node: GraphNode) {
  return returnsItems(node) ? TRANSFORM_DEFAULTS.code : PRINTING_CODE;
}

/** The form of a Code step; saved first versions keep theirs (spec W13). */
export function CodeSettings(props: SettingsProps) {
  return returnsItems(props.node) ? <CodeFields {...props} /> : <PrintingCodeFields {...props} />;
}

/** What the code printed, for finding out what it did. */
export function PrintedText({ text }: { text: unknown }) {
  const label = useLabel();
  if (typeof text !== "string" || !text) return null;
  return (
    <section className="space-y-2">
      <h4 className="text-xs font-semibold text-muted">{label("printed")}</h4>
      <pre className="max-h-64 overflow-x-scroll overflow-y-auto rounded-control bg-foreground/5 p-3 text-xs">
        {text}
      </pre>
    </section>
  );
}
