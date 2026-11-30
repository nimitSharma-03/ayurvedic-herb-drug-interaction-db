import type { DocumentedInteractionsResponse } from "./types";

export interface ExamplePair {
  a: string;
  b: string;
}

/**
 * Documented herb-drug pairs from the API, herb first, as one-click examples
 * for the checker. Names come from the response, so no page names a medicine
 * of its own. Each herb and each drug is used once, so the examples differ.
 */
export function examplePairs(data: DocumentedInteractionsResponse, max = 3): ExamplePair[] {
  const seen = new Set<string>();
  const pairs: ExamplePair[] = [];
  for (const record of data.results) {
    const [herb, drug] =
      record.medicine_a.medicine_type === "herb"
        ? [record.medicine_a, record.medicine_b]
        : [record.medicine_b, record.medicine_a];
    if (seen.has(herb.id) || seen.has(drug.id)) continue;
    seen.add(herb.id);
    seen.add(drug.id);
    pairs.push({ a: herb.name, b: drug.name });
    if (pairs.length === max) break;
  }
  return pairs;
}
