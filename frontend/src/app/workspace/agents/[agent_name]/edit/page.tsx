"use client";

import { useParams } from "next/navigation";

import { EditAgentPage } from "@/components/workspace/agents/agent-form-page";

export default function AgentEditPage() {
  const { agent_name: name } = useParams<{ agent_name: string }>();
  return <EditAgentPage name={decodeURIComponent(name)} />;
}
