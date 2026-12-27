// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { afterEach, expect, it, vi } from "vitest";
import { createI18n } from "@/shared/i18n";
import { AppsPage } from "./apps-page";

vi.mock("@/features/templates", () => ({ TemplateSection: () => null }));
vi.mock("./create-app-dialog", () => ({ CreateAppDialog: () => null }));
const state = vi.hoisted(() => ({ loading: false }));
vi.mock("./app-queries", () => ({
  useApps: () => ({
    data: state.loading
      ? undefined
      : ["Support", "Finance", "Sales", "Research"].map((name) => ({
          id: name,
          name,
          model: { model: "Model" },
          created_at: "2026-01-01T00:00:00Z",
        })),
  }),
  useAppDeployments: () => ({ data: [] }),
}));
vi.mock("@tanstack/react-query", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@tanstack/react-query")>()),
  useQueries: () => [
    { data: { checks: [{ status: "warning" }] } },
    { data: { checks: [{ status: "missing" }, { status: "blocked" }] } },
    { isPending: true },
    { isError: true },
  ],
}));
afterEach(() => {
  cleanup();
  state.loading = false;
});
it("filters on actionable checks and keeps unknown readiness out of both counts", () => {
  render(
    <I18nextProvider i18n={createI18n("en")}>
      <AppsPage />
    </I18nextProvider>,
  );
  expect(screen.getAllByRole("link")).toHaveLength(4);
  fireEvent.click(screen.getByRole("button", { name: /Ready 1/ }));
  expect(screen.getByRole("link").getAttribute("href")).toBe("/agents/Support");
  fireEvent.click(screen.getByRole("button", { name: /Needs setup 1/ }));
  fireEvent.click(screen.getByRole("button", { name: "List" }));
  expect(screen.getByRole("link").getAttribute("href")).toBe("/agents/Finance");
  expect(screen.getByText("2 to fix")).toBeTruthy();
});

it("keeps the toolbar and typed search when the first response arrives", () => {
  state.loading = true;
  const i18n = createI18n("en");
  const page = (
    <I18nextProvider i18n={i18n}>
      <AppsPage />
    </I18nextProvider>
  );
  const view = render(page);
  const search = screen.getByRole("searchbox");
  fireEvent.change(search, { target: { value: "Finance" } });
  expect(screen.queryByRole("link")).toBeNull();
  state.loading = false;
  view.rerender(
    <I18nextProvider i18n={i18n}>
      <AppsPage />
    </I18nextProvider>,
  );
  expect(screen.getByRole("searchbox")).toBe(search);
  expect(screen.getByRole("link").textContent).toContain("Finance");
});
