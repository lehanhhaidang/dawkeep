// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { I18nextProvider } from "react-i18next";
import { createI18n } from "@/shared/i18n";
import { CatalogToolbar, NoResults, useCatalog } from "./catalog";

afterEach(cleanup);
function Catalog() {
  const catalog = useCatalog();
  return (
    <>
      <CatalogToolbar
        catalog={catalog}
        search="Search"
        filters={[
          { value: "all", label: "All", count: 2 },
          { value: "ready", label: "Ready", count: 1 },
        ]}
      />
      {catalog.matches("ready", "Đơn hàng") && <p>Orders</p>}
      {catalog.matches("unknown", "Đổi trả") && <p>Returns</p>}
      <NoResults reset={catalog.reset} />
    </>
  );
}
it("combines Vietnamese search with filters and resets both", () => {
  render(
    <I18nextProvider i18n={createI18n("en")}>
      <Catalog />
    </I18nextProvider>,
  );
  const input = screen.getByRole("searchbox");
  fireEvent.change(input, { target: { value: "  DOI TRA " } });
  expect(screen.queryByText("Orders")).toBeNull();
  expect(screen.getByText("Returns")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /Ready/ }));
  expect(screen.queryByText("Returns")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
  expect(screen.getByText("Returns")).toBeTruthy();
  expect(screen.getByText("Orders")).toBeTruthy();
});
