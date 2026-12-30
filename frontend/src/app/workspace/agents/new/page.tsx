"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { CreateAgentPage } from "@/components/workspace/agents/agent-form-page";

function NewAgent() {
  const copyOf = useSearchParams().get("copy") ?? undefined;
  return <CreateAgentPage key={copyOf} copyOf={copyOf} />;
}

export default function NewAgentPage() {
  return (
    <Suspense>
      <NewAgent />
    </Suspense>
  );
}
