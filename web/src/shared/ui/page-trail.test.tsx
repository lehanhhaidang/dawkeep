// @vitest-environment jsdom

import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

import { PageTrail, PageTrailProvider, PageTrailSlot } from "./page-trail";

afterEach(cleanup);

it("puts the place of a page into the top bar, and takes it away with the page", () => {
  const view = (page: boolean) => (
    <PageTrailProvider>
      <nav aria-label="Breadcrumb">
        <PageTrailSlot />
      </nav>
      {page ? <PageTrail items={[{ label: "Cases", href: "/cases" }, { label: "CVs" }]} /> : null}
    </PageTrailProvider>
  );
  const { rerender } = render(view(true));
  const trail = within(screen.getByRole("navigation", { name: "Breadcrumb" }));
  expect(trail.getByRole("link", { name: "Cases" }).getAttribute("href")).toBe("/cases");
  expect(trail.getByText("CVs").getAttribute("aria-current")).toBe("page");

  rerender(view(false));
  expect(trail.queryByText("CVs")).toBeNull();
});
