import { Button as BaseButton } from "@base-ui/react/button";
import type { ComponentProps } from "react";

import { cx } from "./class-names";

const variants = {
  primary: "border border-primary bg-primary text-primary-foreground shadow-xs hover-solid",
  secondary: "border border-border bg-surface text-foreground shadow-xs hover-fill",
  ghost: "text-muted hover-fill not-data-disabled:hover:text-foreground",
  danger: "border border-danger bg-danger text-danger-foreground shadow-xs hover-solid",
} as const;

export type ButtonVariant = keyof typeof variants;

export type ButtonProps = Omit<ComponentProps<typeof BaseButton>, "className"> & {
  variant?: ButtonVariant;
  /** `sm` is for toolbars and panel headers. */
  size?: "md" | "sm";
  className?: string;
};

export function Button({
  variant = "primary",
  size = "md",
  className,
  type = "button",
  ...props
}: ButtonProps) {
  return (
    <BaseButton
      type={type}
      className={cx(
        "inline-flex min-w-0 max-w-full cursor-pointer items-center justify-center rounded-control text-center font-medium leading-tight wrap-anywhere select-none",
        "transition-[scale,filter,background-color,border-color,box-shadow,color] duration-150 ease-out motion-reduce:transition-none",
        "not-data-disabled:active:scale-[0.975] motion-reduce:active:scale-100",
        "[&_svg]:shrink-0 data-disabled:cursor-not-allowed data-disabled:opacity-50",
        size === "sm" ? "h-7 gap-1.5 px-2.5 text-xs" : "h-9 gap-2 px-3.5 text-sm",
        variants[variant],
        className,
      )}
      {...props}
    />
  );
}
