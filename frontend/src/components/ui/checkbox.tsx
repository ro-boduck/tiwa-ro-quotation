"use client";

import * as React from "react";
import * as CheckboxPrimitive from "@radix-ui/react-checkbox";
import { Check } from "lucide-react";

import { cn } from "@/lib/utils";

function Checkbox({
  className,
  ...props
}: React.ComponentProps<typeof CheckboxPrimitive.Root>) {
  return (
    <CheckboxPrimitive.Root
      data-slot="checkbox"
      className={cn(
        "peer size-[18px] shrink-0 cursor-pointer rounded-[5px] border border-[#94A3B8] bg-[#F8FAFC] shadow-[inset_0_1px_2px_rgba(15,23,42,0.08),0_1px_0_rgba(255,255,255,0.9)] transition-all outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 data-[state=checked]:border-[#2A2D71] data-[state=checked]:bg-gradient-to-b data-[state=checked]:from-[#4649AC] data-[state=checked]:to-[#343787] data-[state=checked]:text-white data-[state=checked]:shadow-[0_1px_2px_rgba(30,34,100,0.28),inset_0_1px_0_rgba(255,255,255,0.25)]",
        className
      )}
      {...props}
    >
      <CheckboxPrimitive.Indicator
        data-slot="checkbox-indicator"
        className="grid place-content-center text-current"
      >
        <Check className="size-3.5" strokeWidth={2.5} />
      </CheckboxPrimitive.Indicator>
    </CheckboxPrimitive.Root>
  );
}

export { Checkbox };
