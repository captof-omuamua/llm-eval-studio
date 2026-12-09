export function expectedText(expected: Record<string, unknown> | null | undefined): string {
  if (!expected) return "";
  if ("answer" in expected) return String(expected.answer);
  if ("label" in expected) return String(expected.label);
  if ("fields" in expected) return JSON.stringify(expected.fields, null, 2);
  if ("pattern" in expected) return `/${String(expected.pattern)}/`;
  return JSON.stringify(expected, null, 2);
}

export function inputPreview(input: Record<string, unknown> | null | undefined, max = 120): string {
  if (!input) return "";
  const first = Object.values(input).find((v) => typeof v === "string") as string | undefined;
  const s = (first ?? JSON.stringify(input)).replace(/\s+/g, " ");
  return s.length > max ? `${s.slice(0, max - 1)}…` : s;
}
