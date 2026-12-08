"use client";

import * as React from "react";
import * as ProgressPrimitive from "@radix-ui/react-progress";

import { cn } from "@/lib/utils";

function Progress({
  className,
  value,
  ...props
}: React.ComponentProps<typeof ProgressPrimitive.Root>) {
  return (
    <ProgressPrimitive.Root
      data-slot="progress"
      className={cn(
        "bg-[#E2E8F0] relative h-2 w-full overflow-hidden rounded-full border border-[#CBD5E1]/70 shadow-[inset_0_1.5px_2.5px_rgba(15,23,42,0.12),0_1px_0_rgba(255,255,255,0.85)]",
        className
      )}
      {...props}
    >
      <ProgressPrimitive.Indicator
        data-slot="progress-indicator"
        className="bg-gradient-to-b from-[#5559C4] to-[#3B3E95] h-full w-full flex-1 rounded-full shadow-[inset_0_1px_0_rgba(255,255,255,0.35)] transition-transform duration-300"
        style={{ transform: `translateX(-${100 - (value || 0)}%)` }}
      />
    </ProgressPrimitive.Root>
  );
}

export { Progress };
