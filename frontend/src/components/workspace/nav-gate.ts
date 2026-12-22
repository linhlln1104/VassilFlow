"use client";

import { useAuth } from "@/core/auth/AuthProvider";
import {
  useHarnessSearchFeature,
  useWorkBoardFeature,
} from "@/core/features/hooks";
import type { NavGateContext } from "@/core/settings/nav-layout";
import { isStaticWebsiteOnly } from "@/core/static-mode";

/**
 * Builds the availability context the sidebar and the customization dialog
 * pass to every registry entry.
 *
 * The context carries only the inputs that exist today: the signed-in user and
 * static mode, plus one boolean per switchable feature. The Agents entry needs
 * no switch: the catalog stays readable while custom-agent management is off.
 * A switchable entry adds its boolean here next to the hook that owns the
 * feature, and declares the matching gate in `nav-registry.ts`.
 */
export function useNavGateContext(): NavGateContext {
  const { user } = useAuth();
  const workBoard = useWorkBoardFeature();
  const harnessSearch = useHarnessSearchFeature();
  return {
    user,
    staticMode: isStaticWebsiteOnly(),
    workBoard: workBoard.enabled,
    harnessSearch: harnessSearch.enabled,
  };
}
