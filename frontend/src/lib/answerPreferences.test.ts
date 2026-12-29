import { afterEach, describe, expect, it, vi } from "vitest";
import {
  adjustAnswerTextSize,
  readAnswerTextSize,
  saveAnswerTextSize,
} from "./answerPreferences";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("answer text size preferences", () => {
  it("defaults to medium when storage is unavailable or the saved value is invalid", () => {
    expect(readAnswerTextSize(null)).toBe("medium");
    expect(
      readAnswerTextSize({
        getItem: () => "extra-large",
        setItem: () => undefined,
      }),
    ).toBe("medium");
  });

  it("restores and saves a supported size", () => {
    const values = new Map<string, string>();
    const storage = {
      getItem: (key: string) => values.get(key) ?? null,
      setItem: (key: string, value: string) => values.set(key, value),
    };

    saveAnswerTextSize("large", storage);
    expect(readAnswerTextSize(storage)).toBe("large");
  });

  it("falls back safely when accessing browser storage throws", () => {
    vi.stubGlobal(
      "window",
      Object.defineProperty({}, "localStorage", {
        get() {
          throw new Error("storage blocked");
        },
      }),
    );

    expect(readAnswerTextSize()).toBe("medium");
    expect(() => saveAnswerTextSize("small")).not.toThrow();
  });

  it("steps through three sizes and clamps at each end", () => {
    expect(adjustAnswerTextSize("medium", -1)).toBe("small");
    expect(adjustAnswerTextSize("medium", 1)).toBe("large");
    expect(adjustAnswerTextSize("small", -1)).toBe("small");
    expect(adjustAnswerTextSize("large", 1)).toBe("large");
  });
});
