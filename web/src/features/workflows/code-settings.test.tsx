// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { I18nextProvider } from "react-i18next";
import { afterEach, expect, it, vi } from "vitest";

import { createI18n } from "@/shared/i18n";

import { PrintedText } from "./code-settings";
import type { GraphNode } from "./graph";
import { codeProblems, PRINTING_CODE, TRANSFORM_DEFAULTS } from "./transform-config";
import { TransformSettings } from "./transform-settings";

afterEach(cleanup);

const onSave = vi.fn<(settings: Record<string, unknown>) => void>();
const saved = () => onSave.mock.lastCall?.[0] ?? {};

function Form({ version, start }: { version: number; start: Record<string, unknown> }) {
  const [settings, setSettings] = useState(start);
  const node: GraphNode = {
    key: "a",
    type: "code",
    version,
    title: "",
    position: { x: 0, y: 0 },
    settings,
  };
  return (
    <I18nextProvider i18n={createI18n("en")}>
      <TransformSettings
        node={node}
        settings={settings}
        variables={["rate.text"]}
        issueOf={(setting) => ({ setting, message: null })}
        onChange={(next) => {
          onSave(next);
          setSettings(next);
        }}
      />
    </I18nextProvider>
  );
}

it("edits code that returns its items, with a schema only when asked for", () => {
  render(<Form version={2} start={TRANSFORM_DEFAULTS.code as Record<string, unknown>} />);

  fireEvent.change(screen.getByLabelText("Python program"), { target: { value: "return []" } });
  expect(saved().code).toBe("return []");
  expect(screen.queryByLabelText("Output JSON Schema")).toBeNull();

  fireEvent.click(screen.getByRole("checkbox", { name: "Check every item against a schema" }));
  expect(screen.getByLabelText("Output JSON Schema")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("Output JSON Schema"), { target: { value: "{" } });
  expect(screen.getByLabelText("Output JSON Schema")).toHaveProperty("value", "{");
  expect(codeProblems(saved())).toContain("output_schema");
  fireEvent.click(screen.getByRole("checkbox", { name: "Check every item against a schema" }));
  expect("output_schema" in saved()).toBe(false);
});

it("keeps the form of a saved first version, and adds none of the new settings", () => {
  render(<Form version={1} start={PRINTING_CODE} />);

  expect(screen.queryByText("Values from other steps")).toBeNull();
  expect(screen.getByLabelText("Output JSON Schema")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("Python program"), { target: { value: "print(1)" } });
  expect(Object.keys(saved()).toSorted()).toEqual(["code", "mode", "output_schema", "source"]);
});

it("shows what the code printed, and nothing when it printed nothing", () => {
  const show = (text: unknown) => (
    <I18nextProvider i18n={createI18n("en")}>
      <PrintedText text={text} />
    </I18nextProvider>
  );
  const { rerender, container } = render(show("rows 2\n"));
  expect(screen.getByText("rows 2")).toBeTruthy();
  rerender(show(""));
  expect(container.innerHTML).toBe("");
});
