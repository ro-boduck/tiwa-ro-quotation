"use client";

import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

const raisedButtonVariants = cva(
  "relative inline-flex items-center justify-center gap-2 whitespace-nowrap font-semibold cursor-pointer select-none subpixel-antialiased transition-[transform,box-shadow,background-color,border-color,filter,opacity] duration-150 ease-[cubic-bezier(0.22,1,0.36,1)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 disabled:shadow-none disabled:translate-y-0 disabled:scale-100 aria-disabled:pointer-events-none aria-disabled:opacity-50 aria-disabled:shadow-none [&_svg]:pointer-events-none [&_svg:not([class*='size-'])]:size-4 shrink-0 [&_svg]:shrink-0 hover:-translate-y-[1px] active:translate-y-[1.5px] active:scale-[0.975] active:duration-75 motion-reduce:transform-none motion-reduce:transition-colors before:pointer-events-none before:absolute before:inset-0 before:border-t before:border-white/40 before:bg-gradient-to-b before:from-white/20 before:to-transparent before:transition-opacity before:duration-150 hover:before:opacity-100 active:before:opacity-35",
  {
    variants: {
      variant: {
        default:
          "bg-gradient-to-b from-[#4649AC] to-[#343787] text-white border border-[#2A2D71] shadow-[0_2px_4px_rgba(30,34,100,0.28),0_1px_1px_rgba(15,23,42,0.14),inset_0_1px_0_rgba(255,255,255,0.28)] hover:from-[#5054BC] hover:to-[#3B3E95] hover:shadow-[0_4px_10px_rgba(30,34,100,0.32),0_1.5px_3px_rgba(15,23,42,0.16),inset_0_1px_0_rgba(255,255,255,0.38)] active:shadow-[inset_0_2px_4px_rgba(15,23,42,0.32),0_0.5px_1px_rgba(15,23,42,0.12)] aria-pressed:shadow-[inset_0_2px_4px_rgba(15,23,42,0.28)]",
        surface:
          "bg-gradient-to-b from-white to-[#F2F5FA] text-[#0F172A] border border-[#CBD5E1] shadow-[0_1px_2px_rgba(15,23,42,0.08),0_2px_4px_rgba(15,23,42,0.04),inset_0_1px_0_rgba(255,255,255,0.95)] hover:from-white hover:to-[#E9EEF7] hover:border-[#94A3B8] hover:shadow-[0_3px_8px_rgba(15,23,42,0.1),0_1px_2px_rgba(15,23,42,0.06),inset_0_1px_0_#FFFFFF] active:shadow-[inset_0_2px_4px_rgba(15,23,42,0.14)] aria-pressed:bg-[#EEF2FF] aria-pressed:border-[#3B3E95]/40 aria-pressed:text-[#3B3E95]",
        destructive:
          "bg-gradient-to-b from-[#EF4444] to-[#C81E1E] text-white border border-[#991B1B] shadow-[0_2px_4px_rgba(185,28,28,0.28),inset_0_1px_0_rgba(255,255,255,0.28)] hover:from-[#F45353] hover:to-[#DC2626] hover:shadow-[0_4px_10px_rgba(185,28,28,0.32),inset_0_1px_0_rgba(255,255,255,0.36)] active:shadow-[inset_0_2px_4px_rgba(127,29,29,0.34)]",
      },
      size: {
        default: "min-h-[40px] h-10 px-4 py-2 rounded-[10px] text-[13.5px] before:rounded-[10px]",
        sm: "min-h-[36px] h-9 px-3.5 py-1.5 rounded-[9px] text-[12.5px] before:rounded-[9px]",
        lg: "min-h-[46px] h-[46px] px-5 py-2.5 rounded-[11px] text-[14px] before:rounded-[11px]",
        icon: "size-9 rounded-[9px] before:rounded-[9px]",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
);

function RaisedButton({
  className,
  variant,
  size,
  asChild = false,
  ...props
}: React.ComponentProps<"button"> &
  VariantProps<typeof raisedButtonVariants> & {
    asChild?: boolean;
  }) {
  const Comp = asChild ? Slot : "button";
  return (
    <Comp
      data-slot="raised-button"
      className={cn(raisedButtonVariants({ variant, size, className }))}
      {...props}
    />
  );
}

export { RaisedButton, raisedButtonVariants };
