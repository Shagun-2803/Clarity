import { describe, expect, it } from "vitest";
import { formatApiErrors } from "./errors";

describe("formatApiErrors", () => {
  it("joins DRF field errors into readable lines", () => {
    expect(
      formatApiErrors({
        username: ["A user with that username already exists."],
        password: ["This password is too short.", "This password is too common."],
      }),
    ).toBe(
      "username: A user with that username already exists.\n" +
        "password: This password is too short. This password is too common.",
    );
  });

  it("shows non-field errors and 'detail' without a prefix", () => {
    expect(formatApiErrors({ detail: "Not found." })).toBe("Not found.");
    expect(formatApiErrors({ non_field_errors: ["Bad combo."] })).toBe("Bad combo.");
  });

  it("falls back when the body is not a DRF error object", () => {
    expect(formatApiErrors(undefined, "Registration failed.")).toBe("Registration failed.");
    expect(formatApiErrors("<html>500</html>", "Oops")).toBe("Oops");
  });
});
