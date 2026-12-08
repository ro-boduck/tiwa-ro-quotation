import * as React from "react";

import { cn } from "@/lib/utils";

function Skeleton({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="skeleton"
      className={cn(
        "animate-pulse rounded-[8px] bg-[#E2E8F0]/80 shadow-[inset_0_1px_2px_rgba(15,23,42,0.05)]",
        className
      )}
      {...props}
    />
  );
}

export { Skeleton };
