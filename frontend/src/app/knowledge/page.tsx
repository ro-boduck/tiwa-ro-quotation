"use client";

import { WorkspaceTopbar } from "@/components/AppShell";
import { RagAssistantPanel } from "@/components/RagAssistantPanel";

export default function KnowledgeBasePage() {
  return (
    <div className="flex flex-col h-[100dvh]">
      <WorkspaceTopbar title="Manual Teknis DuPont FilmTec™" />
      <div className="flex-1 min-h-0 flex flex-col">
        <RagAssistantPanel />
      </div>
    </div>
  );
}
