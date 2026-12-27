"use client";
import { Search } from "lucide-react";
import { type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";
import { Input } from "./input";
import { Button } from "./button";

function fold(text: string) {
  return text.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "").replaceAll("đ", "d");
}

export function useCatalog() {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  const term = fold(query.trim());
  return {
    query,
    setQuery,
    filter,
    setFilter,
    matches: (value: string, text: string) =>
      (filter === "all" || filter === value) && fold(text).includes(term),
    reset: () => {
      setFilter("all");
      setQuery("");
    },
  };
}

export function CatalogToolbar({
  catalog,
  filters,
  search,
  children,
  loading = false,
}: {
  catalog: ReturnType<typeof useCatalog>;
  filters: { value: string; label: string; count: number }[];
  search: string;
  children?: ReactNode;
  loading?: boolean;
}) {
  return (
    <div className="flex min-w-0 flex-col-reverse gap-1 border-b border-border xl:flex-row xl:items-end xl:justify-between">
      <div className="flex min-w-0 flex-wrap gap-x-3 lg:gap-x-6">
        {filters.map(({ value, label, count }) => (
          <button
            key={value}
            type="button"
            aria-pressed={catalog.filter === value}
            className="flex h-11 cursor-pointer items-center gap-1.5 border-b-2 border-transparent text-xs font-medium text-muted rounded-t-control transition-colors hover-fill hover:text-foreground aria-pressed:border-primary aria-pressed:text-primary dark:aria-pressed:text-focus motion-reduce:transition-none sm:text-[13px]"
            onClick={() => catalog.setFilter(value)}
          >
            {label}{" "}
            <span className="rounded bg-current/5 px-1.5 py-0.5 text-[11px] tabular-nums">
              {loading ? <span aria-hidden className="inline-block w-2" /> : count}
            </span>
          </button>
        ))}
      </div>
      <div className="flex items-center gap-3 xl:pb-2.5">
        <div className="relative flex-1 xl:w-52">
          <Search
            aria-hidden
            size={15}
            className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted"
          />
          <Input
            aria-label={search}
            type="search"
            placeholder={search}
            value={catalog.query}
            onChange={(e) => catalog.setQuery(e.target.value)}
            className="pl-9! shadow-none!"
          />
        </div>
        {children}
      </div>
    </div>
  );
}

export function NoResults({ reset }: { reset: () => void }) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col items-center gap-3 py-12">
      <p role="status" className="text-sm text-muted">
        {t("catalog.none")}
      </p>
      <Button variant="secondary" onClick={reset}>
        {t("catalog.reset")}
      </Button>
    </div>
  );
}
