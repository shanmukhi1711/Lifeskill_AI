export type PlainStatusTone = "teal" | "indigo" | "amber" | "rose" | "neutral";

export interface PlainStatusMeta {
  label: "Strong" | "Needs Verification" | "At Risk" | "Unassessed";
  tone: PlainStatusTone;
  description: string;
}

export function getPlainStatus(
  knowledgeState: string,
  epistemicUncertainty?: number
): PlainStatusMeta {
  if (
    knowledgeState === "Verified Mastery" ||
    knowledgeState === "Practically Validated"
  ) {
    return {
      label: "Strong",
      tone: "teal",
      description: "Supported by consistent, calibrated diagnostic or practical evidence.",
    };
  }
  if (
    knowledgeState === "Fragile Mastery (High Risk)" ||
    knowledgeState === "At-Risk / Decaying"
  ) {
    return {
      label: "At Risk",
      tone: "rose",
      description: "Needs targeted review due to overconfident errors, misconceptions, or decay risk.",
    };
  }
  if (
    knowledgeState === "Partial Understanding" ||
    (typeof epistemicUncertainty === "number" && epistemicUncertainty < 0.99 && epistemicUncertainty > 0.35)
  ) {
    return {
      label: "Needs Verification",
      tone: "amber",
      description: "Foundational signal exists, but more evidence is needed before confirming mastery.",
    };
  }
  return {
    label: "Unassessed",
    tone: "neutral",
    description: "No diagnostic or practical attempts recorded yet.",
  };
}
