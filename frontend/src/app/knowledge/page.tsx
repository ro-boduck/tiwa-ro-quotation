"use client";

import { WorkspaceTopbar } from "@/components/AppShell";
import { RagAssistantPanel } from "@/components/RagAssistantPanel";

export default function KnowledgeBasePage() {
  return (
    <div>
      <WorkspaceTopbar title="Manual Teknis DuPont FilmTec™" />
      <div className="max-w-[1160px] mx-auto px-4 md:px-8 pt-4 pb-6">
        <RagAssistantPanel />
      </div>
    </div>
  );
}
