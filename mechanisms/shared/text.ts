/** `text` with every control, format and line-breaking character but the newline escaped as JSON does. */
export function visible(text: string): string {
  return text.replace(/(?!\n)[\p{C}\p{Zl}\p{Zp}]/gu, escaped);
}

const escaped = (c: string): string => Array.from({ length: c.length }, (_, i) => `\\u${c.charCodeAt(i).toString(16).padStart(4, "0")}`).join("");

/**
 * Text that a file, a packet or a model supplied, as one quoted line: a JSON string with every
 * control, format and line-breaking character escaped, cut at `max` characters. It cannot start a
 * line, end its own quotes, move the cursor or spell a tag.
 */
export function asData(value: string, max = 300): string {
  const chars = Array.from(value);
  const cut = chars.length > max ? `${chars.slice(0, max).join("")}...` : value;
  return JSON.stringify(cut).replace(/[<>&`\p{C}\p{Zl}\p{Zp}]/gu, escaped);
}

/**
 * `JSON.parse` that refuses an object giving a key twice, at any depth. `JSON.parse` keeps the last
 * one without a word, so a reader sees the first value and the program checks the other.
 */
export function parseUniqueJson(text: string): unknown {
  const value: unknown = JSON.parse(text);
  const open: (Set<string> | undefined)[] = [];
  // The text is valid JSON here, so a string followed by a colon is a key.
  for (const [token, key] of text.matchAll(/("(?:[^"\\]|\\.)*")\s*:|"(?:[^"\\]|\\.)*"|[{}[\]]/g)) {
    if (token === "{") open.push(new Set());
    else if (token === "[") open.push(undefined);
    else if (token === "}" || token === "]") open.pop();
    else if (key !== undefined) {
      const name = JSON.parse(key) as string;
      const seen = open.at(-1)!;
      if (seen.has(name)) throw new Error(`the key ${asData(name, 60)} is given twice`);
      seen.add(name);
    }
  }
  return value;
}
