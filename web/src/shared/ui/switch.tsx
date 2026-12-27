"use client";

import { Switch as BaseSwitch } from "@base-ui/react/switch";
import type { ComponentProps } from "react";

import { cx } from "./class-names";

export type SwitchProps = Omit<ComponentProps<typeof BaseSwitch.Root>, "className" | "children"> & {
  className?: string;
};

/** Tactile pill toggle built on Base UI `Switch` with inset track depth and spring thumb motion. */
export function Switch({ className, ...props }: SwitchProps) {
  return (
    <BaseSwitch.Root
      className={cx(
        "group/switch inline-flex h-5.5 w-10 shrink-0 cursor-pointer items-center rounded-full border border-transparent bg-muted/35 p-0.5",
        "shadow-inner transition-[background-color,border-color,box-shadow] duration-200 motion-reduce:transition-none",
        "not-data-disabled:hover:border-muted/65",
        "data-checked:border-primary data-checked:bg-primary data-checked:shadow-none",
        "data-disabled:cursor-not-allowed data-disabled:opacity-50",
        className,
      )}
      {...props}
    >
      <BaseSwitch.Thumb
        className={cx(
          "block size-4 rounded-full bg-primary-foreground shadow-[0_1px_3px_rgb(0_0_0/0.35),inset_0_1px_0_rgb(255_255_255/0.3)]",
          "transition-[translate,width,background-color] duration-150 ease-out motion-reduce:transition-none",
          "motion-safe:group-active/switch:w-4.5 data-checked:translate-x-4.5 data-checked:bg-primary-foreground motion-safe:data-checked:group-active/switch:translate-x-4",
        )}
      />
    </BaseSwitch.Root>
  );
}
