"use client";

import { useAuth } from "@/core/auth/AuthProvider";
import type { NavGateContext } from "@/core/settings/nav-layout";
import { isStaticWebsiteOnly } from "@/core/static-mode";

/**
 * Builds the availability context the sidebar and the customization dialog
 * pass to every registry entry.
 *
 * The context carries only the inputs that exist today: the signed-in user and
 * static mode. The Agents entry needs no switch: the catalog stays readable
 * while custom-agent management is off. A future switchable entry adds its
 * boolean here next to the hook that owns the feature, and declares the matching
 * gate in `nav-registry.ts`.
 */
export function useNavGateContext(): NavGateContext {
  const { user } = useAuth();
  return {
    user,
    staticMode: isStaticWebsiteOnly(),
  };
}
