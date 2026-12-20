// Pure helpers for the category suggestions shown in the transaction form.
// The model itself runs on the server (POST /api/transactions/suggest-category/).

export interface Suggestion {
  category: number;
  category_name: string;
  probability: number;
}

export interface SuggestionResponse {
  suggestions: Suggestion[];
  trained_on: number;
}

// Only pre-select a category when the model is fairly sure; otherwise just show the options.
export const AUTO_SELECT_THRESHOLD = 0.6;

export function shouldRequestSuggestions(description: string, isEditing: boolean): boolean {
  return !isEditing && description.trim().length >= 3;
}

export function autoSelectCategory(
  suggestions: Suggestion[],
  userChoseCategory: boolean,
  threshold = AUTO_SELECT_THRESHOLD,
): number | null {
  if (userChoseCategory || suggestions.length === 0) return null;
  const [top] = suggestions;
  return top.probability >= threshold ? top.category : null;
}

export function formatProbability(p: number): string {
  const percent = Math.round(p * 100);
  return percent === 0 && p > 0 ? "<1%" : `${percent}%`;
}
