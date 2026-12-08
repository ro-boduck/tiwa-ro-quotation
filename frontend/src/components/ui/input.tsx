import * as React from "react";

import { cn } from "@/lib/utils";

function Input({ className, type, ...props }: React.ComponentProps<"input">) {
  return (
    <input
      type={type}
      data-slot="input"
      className={cn(
        "flex h-10 w-full min-w-0 rounded-[9px] border border-[#CBD5E1] bg-[#F8FAFC] px-3 py-2 text-[14px] text-[#0F172A] shadow-[inset_0_1.5px_2.5px_rgba(15,23,42,0.06),0_1px_0_rgba(255,255,255,0.9)] transition-[background-color,border-color,box-shadow] outline-none placeholder:text-[#94A3B8] focus-visible:bg-white focus-visible:border-[#4F6BED] focus-visible:ring-[3px] focus-visible:ring-[#EEF2FF] disabled:pointer-events-none disabled:cursor-not-allowed disabled:opacity-55 aria-invalid:border-[#DC2626] aria-invalid:ring-[#FEE2E2]",
        className
      )}
      {...props}
    />
  );
}

export { Input };
