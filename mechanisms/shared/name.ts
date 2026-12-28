import { asData } from "./text";

/**
 * A name that a file or a model supplied, for a message: as it is when it holds only letters,
 * digits and the marks of a path or a model id, otherwise quoted by `asData`.
 */
export function asName(value: string, max = 300): string {
  return value.length <= max && /^[\p{L}\p{N}_.@~/\\][\p{L}\p{N}_.@~/\\:+^-]*$/u.test(value) ? value : asData(value, max);
}
