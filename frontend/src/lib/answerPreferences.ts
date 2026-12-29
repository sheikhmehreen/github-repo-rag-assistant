export type AnswerTextSize = "small" | "medium" | "large";

type StorageLike = Pick<Storage, "getItem" | "setItem">;

const ANSWER_TEXT_SIZE_KEY = "answerTextSize";
const ANSWER_TEXT_SIZES: AnswerTextSize[] = ["small", "medium", "large"];

function browserStorage(): StorageLike | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

export function readAnswerTextSize(
  storage: StorageLike | null = browserStorage(),
): AnswerTextSize {
  try {
    const saved = storage?.getItem(ANSWER_TEXT_SIZE_KEY);
    return ANSWER_TEXT_SIZES.find((size) => size === saved) ?? "medium";
  } catch {
    return "medium";
  }
}

export function saveAnswerTextSize(
  size: AnswerTextSize,
  storage: StorageLike | null = browserStorage(),
): void {
  try {
    storage?.setItem(ANSWER_TEXT_SIZE_KEY, size);
  } catch {
    // Text-size preferences are optional when browser storage is unavailable.
  }
}

export function adjustAnswerTextSize(
  current: AnswerTextSize,
  change: -1 | 1,
): AnswerTextSize {
  const index = ANSWER_TEXT_SIZES.indexOf(current);
  return ANSWER_TEXT_SIZES[
    Math.max(0, Math.min(ANSWER_TEXT_SIZES.length - 1, index + change))
  ];
}
