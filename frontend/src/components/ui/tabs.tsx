"use client";

import * as React from "react";
import * as TabsPrimitive from "@radix-ui/react-tabs";

import { cn } from "@/lib/utils";

function Tabs({
  className,
  ...props
}: React.ComponentProps<typeof TabsPrimitive.Root>) {
  return (
    <TabsPrimitive.Root
      data-slot="tabs"
      className={cn("flex flex-col gap-3", className)}
      {...props}
    />
  );
}

function TabsList({
  className,
  ...props
}: React.ComponentProps<typeof TabsPrimitive.List>) {
  return (
    <TabsPrimitive.List
      data-slot="tabs-list"
      className={cn(
        "bg-[#E9EEF5] text-muted-foreground inline-flex min-h-[42px] w-fit items-center justify-center rounded-[11px] p-1 border border-[#D4DCE7] shadow-[inset_0_1.5px_3px_rgba(15,23,42,0.09),0_1px_0_rgba(255,255,255,0.85)]",
        className
      )}
      {...props}
    />
  );
}

function TabsTrigger({
  className,
  ...props
}: React.ComponentProps<typeof TabsPrimitive.Trigger>) {
  return (
    <TabsPrimitive.Trigger
      data-slot="tabs-trigger"
      className={cn(
        "inline-flex items-center justify-center gap-1.5 rounded-[8px] border border-transparent px-3 py-1.5 text-[13px] font-medium whitespace-nowrap text-[#475569] transition-all cursor-pointer outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50 hover:text-[#0F172A] data-[state=active]:bg-gradient-to-b data-[state=active]:from-white data-[state=active]:to-[#F8FAFC] data-[state=active]:text-[#3B3E95] data-[state=active]:font-semibold data-[state=active]:border-[#D8E1EC] data-[state=active]:shadow-[0_1px_2.5px_rgba(15,23,42,0.12),inset_0_1px_0_rgba(255,255,255,0.95)]",
        className
      )}
      {...props}
    />
  );
}

function TabsContent({
  className,
  ...props
}: React.ComponentProps<typeof TabsPrimitive.Content>) {
  return (
    <TabsPrimitive.Content
      data-slot="tabs-content"
      className={cn("flex-1 outline-none", className)}
      {...props}
    />
  );
}

export { Tabs, TabsList, TabsTrigger, TabsContent };
