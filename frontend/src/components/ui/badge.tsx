import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center justify-center rounded-full border px-2.5 py-0.5 text-xs font-semibold w-fit whitespace-nowrap shrink-0 [&>svg]:size-3 gap-1 [&>svg]:pointer-events-none focus-visible:border-ring focus-visible:ring-ring/50 focus-visible:ring-[3px] transition-[color,box-shadow] overflow-hidden shadow-[0_1px_1.5px_rgba(15,23,42,0.05),inset_0_1px_0_rgba(255,255,255,0.65)]",
  {
    variants: {
      variant: {
        default:
          "border-[#2A2D71]/40 bg-gradient-to-b from-[#4649AC] to-[#343787] text-primary-foreground",
        secondary:
          "border-[#D8E1EC] bg-gradient-to-b from-[#F8FAFC] to-[#EEF2F6] text-secondary-foreground",
        destructive:
          "border-[#FCA5A5] bg-gradient-to-b from-[#FEF2F2] to-[#FEE2E2] text-[#B91C1C]",
        outline:
          "border-[#CBD5E1] bg-gradient-to-b from-white to-[#F8FAFC] text-foreground",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
);

function Badge({
  className,
  variant,
  asChild = false,
  ...props
}: React.ComponentProps<"span"> &
  VariantProps<typeof badgeVariants> & { asChild?: boolean }) {
  const Comp = asChild ? Slot : "span";

  return (
    <Comp
      data-slot="badge"
      className={cn(badgeVariants({ variant }), className)}
      {...props}
    />
  );
}

export { Badge, badgeVariants };
