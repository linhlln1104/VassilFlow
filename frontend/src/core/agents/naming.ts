/** Agent identifiers and the names of copies. */

const MAX_IDENTIFIER_LENGTH = 48;

/** Lower case without accents, so that "lap trinh" finds "Lập trình". */
export function foldText(value: string): string {
  return value
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .replace(/[đĐ]/g, "d")
    .toLowerCase();
}

/**
 * The identifier for a display name: "Lập trình 2" becomes "lap-trinh-2". A
 * name without any Latin letter or digit gives "agent".
 */
export function identifierOf(displayName: string): string {
  const slug = foldText(displayName)
    .replace(/[^a-z0-9]+/g, "-")
    .slice(0, MAX_IDENTIFIER_LENGTH)
    .replace(/^-+|-+$/g, "");
  return slug || "agent";
}

export interface AgentNaming {
  name: string;
  displayName: string;
}

interface TakenNames {
  name: string;
  display_name?: string | null;
}

function withNumber(identifier: string, number: number): string {
  const suffix = `-${number}`;
  return `${identifier.slice(0, MAX_IDENTIFIER_LENGTH - suffix.length).replace(/-+$/, "")}${suffix}`;
}

/** The identifier itself while it is free, or else with the first free number. */
export function freeIdentifier(
  identifier: string,
  taken: readonly TakenNames[],
): string {
  const names = new Set(taken.map((agent) => agent.name.toLowerCase()));
  if (!names.has(identifier)) return identifier;
  let number = 2;
  while (names.has(withNumber(identifier, number))) number += 1;
  return withNumber(identifier, number);
}

/**
 * Names for `count` agents that work side by side: "Lập trình 1", "Lập trình
 * 2" and so on. A number that is in use by the identifier or by the display
 * name is passed over, so more copies of "Lập trình 3" go on after the last.
 */
export function namesOfCopies(
  displayName: string,
  count: number,
  taken: readonly TakenNames[],
): AgentNaming[] {
  const stem =
    displayName.trim().replace(/\s+\d+$/, "") || displayName.trim() || "Agent";
  const identifier = identifierOf(stem);
  const names = new Set(taken.map((agent) => agent.name.toLowerCase()));
  const displayNames = new Set(
    taken.map((agent) => foldText((agent.display_name ?? agent.name).trim())),
  );
  const copies: AgentNaming[] = [];
  for (let number = 1; copies.length < count; number += 1) {
    const copy = {
      name: withNumber(identifier, number),
      displayName: `${stem} ${number}`,
    };
    if (names.has(copy.name) || displayNames.has(foldText(copy.displayName)))
      continue;
    copies.push(copy);
  }
  return copies;
}
