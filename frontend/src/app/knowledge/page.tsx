"use client";

import { WorkspaceTopbar } from "@/components/AppShell";
import { RagAssistantPanel } from "@/components/RagAssistantPanel";

export default function KnowledgeBasePage() {
  return (
    <div>
      <WorkspaceTopbar title="Basis Pengetahuan Teknis RO (DuPont FilmTec™ RAG)" />
      <div className="max-w-[1160px] mx-auto px-5 md:px-8 pt-6 pb-12">
        <RagAssistantPanel />
      </div>
    </div>
  );
}
