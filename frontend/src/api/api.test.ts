import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AxiosError } from "axios";
import { handleResponseError } from "./api";

// Tests only need the fields the handler reads, so build partial errors.
const fakeError = (fields: object) => fields as unknown as AxiosError;

// Minimal browser stand-ins so the tests run in plain Node.
function fakeStorage() {
  const data = new Map<string, string>();
  return {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => void data.set(k, v),
    removeItem: (k: string) => void data.delete(k),
  };
}

let location: { href: string };

beforeEach(() => {
  location = { href: "/" };
  vi.stubGlobal("localStorage", fakeStorage());
  vi.stubGlobal("window", { location });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("handleResponseError", () => {
  it("passes a network error (no response) through instead of crashing", async () => {
    const networkError = fakeError({ message: "Network Error", config: { url: "transactions/" } });
    await expect(handleResponseError(networkError)).rejects.toBe(networkError);
  });

  it("does not redirect when the login request itself returns 401", async () => {
    const badLogin = fakeError({ config: { url: "auth/login/", headers: {} }, response: { status: 401 } });
    await expect(handleResponseError(badLogin)).rejects.toBe(badLogin);
    expect(location.href).toBe("/"); // stays on the page so the error can be shown
  });

  it("sends the user to /login when a 401 arrives and there is no refresh token", async () => {
    localStorage.setItem("access_token", "expired");
    const expired = fakeError({ config: { url: "transactions/", headers: {} }, response: { status: 401 } });
    await expect(handleResponseError(expired)).rejects.toBe(expired);
    expect(location.href).toBe("/login");
    expect(localStorage.getItem("access_token")).toBeNull();
  });

  it("leaves other errors (e.g. 400 validation) alone", async () => {
    const invalid = fakeError({ config: { url: "transactions/", headers: {} }, response: { status: 400 } });
    await expect(handleResponseError(invalid)).rejects.toBe(invalid);
    expect(location.href).toBe("/");
  });
});
