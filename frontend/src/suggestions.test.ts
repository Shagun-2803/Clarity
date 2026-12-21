import { describe, expect, it } from "vitest";
import {
  autoSelectCategory,
  formatProbability,
  shouldRequestSuggestions,
  type Suggestion,
} from "./suggestions";

const s = (category: number, probability: number): Suggestion => ({
  category,
  category_name: `c${category}`,
  probability,
});

describe("shouldRequestSuggestions", () => {
  it("needs at least 3 non-space characters", () => {
    expect(shouldRequestSuggestions("ub", false)).toBe(false);
    expect(shouldRequestSuggestions("  ub  ", false)).toBe(false);
    expect(shouldRequestSuggestions("ube", false)).toBe(true);
  });

  it("is off while editing an existing transaction", () => {
    expect(shouldRequestSuggestions("Uber trip", true)).toBe(false);
  });
});

describe("autoSelectCategory", () => {
  it("picks the top suggestion when it is confident enough", () => {
    expect(autoSelectCategory([s(4, 0.91), s(2, 0.05)], false)).toBe(4);
  });

  it("does not pick when the model is unsure", () => {
    expect(autoSelectCategory([s(4, 0.55), s(2, 0.4)], false)).toBeNull();
  });

  it("never overrides a category the user chose", () => {
    expect(autoSelectCategory([s(4, 0.99)], true)).toBeNull();
  });

  it("handles no suggestions", () => {
    expect(autoSelectCategory([], false)).toBeNull();
  });
});

describe("formatProbability", () => {
  it("shows whole percentages", () => {
    expect(formatProbability(0.9234)).toBe("92%");
    expect(formatProbability(1)).toBe("100%");
  });

  it("does not round tiny chances down to 0%", () => {
    expect(formatProbability(0.0004)).toBe("<1%");
  });
});
