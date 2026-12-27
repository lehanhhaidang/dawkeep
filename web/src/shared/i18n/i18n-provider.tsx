"use client";

import { useEffect, useMemo, type ReactNode } from "react";
import { I18nextProvider } from "react-i18next";

import { createI18n } from "./create-i18n";
import { useLanguagePreference } from "./language-preference";
import type { Language } from "./resources";

export function I18nProvider({ language, children }: { language: Language; children: ReactNode }) {
  const { language: preferred } = useLanguagePreference(language);
  // A streamed page may still be hydrating with the server language. Leave its
  // instance untouched and deliver preference changes through React context.
  const i18n = useMemo(() => createI18n(preferred), [preferred]);
  useEffect(() => {
    document.documentElement.lang = preferred;
  }, [preferred]);

  return <I18nextProvider i18n={i18n}>{children}</I18nextProvider>;
}
