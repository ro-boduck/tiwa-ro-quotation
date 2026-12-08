"use client";

import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

const raisedButtonVariants = cva(
  "relative inline-flex items-center justify-center gap-2 whitespace-nowrap font-semibold cursor-pointer select-none subpixel-antialiased transition-[transform,box-shadow,background-color,opacity] duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg:not([class*='size-'])]:size-4 shrink-0 [&_svg]:shrink-0 active:translate-y-[1px] active:scale-[0.985] before:pointer-events-none before:absolute before:inset-0 before:border-t before:border-white/40 before:bg-gradient-to-b before:from-white/20 before:to-transparent",
  {
    variants: {
      variant: {
        default:
          "bg-gradient-to-b from-[#4649AC] to-[#343787] text-white border border-[#2A2D71] shadow-[0_2px_4px_rgba(30,34,100,0.28),0_1px_1px_rgba(15,23,42,0.14),inset_0_1px_0_rgba(255,255,255,0.28)] hover:from-[#4E52BA] hover:to-[#3B3E95] active:shadow-[inset_0_2px_4px_rgba(15,23,42,0.28)]",
        surface:
          "bg-gradient-to-b from-white to-[#F2F5FA] text-[#0F172A] border border-[#CBD5E1] shadow-[0_1px_2px_rgba(15,23,42,0.08),0_2px_4px_rgba(15,23,42,0.04),inset_0_1px_0_rgba(255,255,255,0.95)] hover:from-white hover:to-[#EBF0F7] hover:border-[#94A3B8] active:shadow-[inset_0_1.5px_3px_rgba(15,23,42,0.12)]",
        destructive:
          "bg-gradient-to-b from-[#EF4444] to-[#C81E1E] text-white border border-[#991B1B] shadow-[0_2px_4px_rgba(185,28,28,0.28),inset_0_1px_0_rgba(255,255,255,0.28)] hover:from-[#F05252] hover:to-[#DC2626] active:shadow-[inset_0_2px_4px_rgba(127,29,29,0.3)]",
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
