// DRF returns validation errors as { field: ["message", ...] } or { detail: "..." }.
// Turn that into text a user can read, one line per field.
const UNPREFIXED = new Set(["detail", "non_field_errors"]);

export function formatApiErrors(data: unknown, fallback = "Something went wrong."): string {
  if (!data || typeof data !== "object" || Array.isArray(data)) return fallback;
  const lines = Object.entries(data as Record<string, unknown>).map(([field, value]) => {
    const text = (Array.isArray(value) ? value : [value]).map(String).join(" ");
    return UNPREFIXED.has(field) ? text : `${field}: ${text}`;
  });
  return lines.length ? lines.join("\n") : fallback;
}
