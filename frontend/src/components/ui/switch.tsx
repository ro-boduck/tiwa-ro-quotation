"use client";

import * as React from "react";
import * as SwitchPrimitive from "@radix-ui/react-switch";

import { cn } from "@/lib/utils";

function Switch({
  className,
  ...props
}: React.ComponentProps<typeof SwitchPrimitive.Root>) {
  return (
    <SwitchPrimitive.Root
      data-slot="switch"
      className={cn(
        "peer inline-flex h-[22px] w-10 shrink-0 cursor-pointer items-center rounded-full border border-[#CBD5E1] bg-[#E2E8F0] p-0.5 shadow-[inset_0_1.5px_3px_rgba(15,23,42,0.14)] transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 data-[state=checked]:border-[#2A2D71] data-[state=checked]:bg-gradient-to-b data-[state=checked]:from-[#4649AC] data-[state=checked]:to-[#343787]",
        className
      )}
      {...props}
    >
      <SwitchPrimitive.Thumb
        data-slot="switch-thumb"
        className="pointer-events-none block size-4 rounded-full bg-gradient-to-b from-white to-[#F1F5F9] shadow-[0_1.5px_3px_rgba(15,23,42,0.28),inset_0_1px_0_#FFFFFF] transition-transform data-[state=checked]:translate-x-[18px] data-[state=unchecked]:translate-x-0"
      />
    </SwitchPrimitive.Root>
  );
}

export { Switch };
