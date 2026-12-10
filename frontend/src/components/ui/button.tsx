import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex cursor-pointer items-center justify-center gap-2 whitespace-nowrap rounded-[9px] text-sm font-medium select-none transition-[transform,box-shadow,background-color,border-color,color,opacity] duration-150 ease-[cubic-bezier(0.22,1,0.36,1)] disabled:pointer-events-none disabled:opacity-50 disabled:shadow-none disabled:translate-y-0 disabled:scale-100 [&_svg]:pointer-events-none [&_svg:not([class*='size-'])]:size-4 shrink-0 [&_svg]:shrink-0 outline-none focus-visible:border-ring focus-visible:ring-ring/50 focus-visible:ring-[3px] hover:-translate-y-[0.75px] active:translate-y-[1.25px] active:scale-[0.975] active:duration-75 motion-reduce:transform-none motion-reduce:transition-colors",
  {
    variants: {
      variant: {
        default:
          "bg-gradient-to-b from-[#4649AC] to-[#343787] text-primary-foreground border border-[#2A2D71] shadow-[0_1.5px_3px_rgba(30,34,100,0.24),inset_0_1px_0_rgba(255,255,255,0.25)] hover:from-[#5054BC] hover:to-[#3B3E95] hover:shadow-[0_3px_8px_rgba(30,34,100,0.28),inset_0_1px_0_rgba(255,255,255,0.35)] active:shadow-[inset_0_2px_4px_rgba(15,23,42,0.3)]",
        destructive:
          "bg-gradient-to-b from-[#EF4444] to-[#C81E1E] text-white border border-[#991B1B] shadow-[0_1.5px_3px_rgba(185,28,28,0.24),inset_0_1px_0_rgba(255,255,255,0.25)] hover:from-[#F45353] hover:to-[#DC2626] hover:shadow-[0_3px_8px_rgba(185,28,28,0.28)] active:shadow-[inset_0_2px_4px_rgba(127,29,29,0.32)]",
        outline:
          "border border-[#CBD5E1] bg-gradient-to-b from-white to-[#F3F6FA] text-[#0F172A] shadow-[0_1px_2px_rgba(15,23,42,0.06),inset_0_1px_0_rgba(255,255,255,0.95)] hover:from-white hover:to-[#EAEFF7] hover:border-[#94A3B8] hover:shadow-[0_2.5px_6px_rgba(15,23,42,0.09),inset_0_1px_0_#FFFFFF] active:shadow-[inset_0_2px_3.5px_rgba(15,23,42,0.12)]",
        secondary:
          "border border-[#D8E1EC] bg-gradient-to-b from-[#F8FAFC] to-[#EDF2F7] text-secondary-foreground shadow-[0_1px_1.5px_rgba(15,23,42,0.05),inset_0_1px_0_rgba(255,255,255,0.9)] hover:to-[#E2E8F0] hover:shadow-[0_2px_5px_rgba(15,23,42,0.08)] active:shadow-[inset_0_1.5px_3px_rgba(15,23,42,0.1)]",
        ghost:
          "hover:bg-[#E9EEF5]/85 hover:text-[#0F172A] active:bg-[#DCE4F0]",
        link: "text-primary underline-offset-4 hover:underline hover:translate-y-0 active:scale-100",
      },
      size: {
        default: "h-9 px-4 py-2",
        sm: "h-8 rounded-md gap-1.5 px-3",
        lg: "h-10 rounded-xl px-6",
        icon: "size-9 rounded-full",
        "icon-sm": "size-8 rounded-full",
        "icon-lg": "size-10 rounded-full",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
);

function Button({
  className,
  variant,
  size,
  asChild = false,
  ...props
}: React.ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & {
    asChild?: boolean;
  }) {
  const Comp = asChild ? Slot : "button";

  return (
    <Comp
      data-slot="button"
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  );
}

export { Button, buttonVariants };
