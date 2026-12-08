import * as React from "react";

import { cn } from "@/lib/utils";

function Textarea({ className, ...props }: React.ComponentProps<"textarea">) {
  return (
    <textarea
      data-slot="textarea"
      className={cn(
        "flex min-h-[96px] w-full rounded-[10px] border border-[#CBD5E1] bg-[#F8FAFC] px-3.5 py-2.5 text-[14px] text-[#0F172A] leading-relaxed shadow-[inset_0_1.5px_2.5px_rgba(15,23,42,0.06),0_1px_0_rgba(255,255,255,0.9)] transition-[background-color,border-color,box-shadow] outline-none placeholder:text-[#94A3B8] focus-visible:bg-white focus-visible:border-[#4F6BED] focus-visible:ring-[3px] focus-visible:ring-[#EEF2FF] disabled:cursor-not-allowed disabled:opacity-55",
        className
      )}
      {...props}
    />
  );
}

export { Textarea };
