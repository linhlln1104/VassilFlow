"use client";

import { useParams } from "next/navigation";

import { ExperimentPage } from "@/components/workspace/harness-search/experiment-page";

export default function WorkspaceExperimentPage() {
  const { experiment_id: experimentId } = useParams<{
    experiment_id: string;
  }>();
  return <ExperimentPage experimentId={experimentId} />;
}
