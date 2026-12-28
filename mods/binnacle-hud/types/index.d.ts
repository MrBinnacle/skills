/** A thought kept in the Log. `at` is an ISO time; `from` is where it was typed; `done` is set while the person has it marked handled. */
export type Thought = { text: string; at: string; from: 'phone' | 'terminal'; done?: boolean }

/** A Memory line or a failed keep. `id` is minted when it is saved and never changes. */
export type Entry = { id: string; text: string }

/** What a saved list holds: an entry, or a bare string saved by 4.1.0. */
export type Saved = Entry | string

/** A saved item as the pane draws it: a bare string has no id, so no key acts on it. */
export type Row = { id: string | null; text: string }

/** The Memory lines a confirmed Send gave Claude's system prompt, and when Send was confirmed (epoch ms). */
export type Approved = { lines: string[]; at: number }

/** The Send the memory section hook last carried (its `at`), when the hook first carried it (epoch ms), and how many lines it held (absent in a record from before 4.5.0). */
export type Delivered = { at: number; since: number; count?: number }

/** A note the side-note agent offered: its key (the turn id it was written with), its cleaned line and details, when it came (epoch ms), how it reached Claude, and whether the person dismissed it. `held` was never sent; `you` went as the person's own prompt; `tips` was handed over in Tips Anywhere; `host` is left to Claude Code's own auto-send. */
export type Note = { key: string; line: string; explanation: string; at: number; how: 'unconfirmed' | 'own turn' | 'waiting' | 'with your message' | 'held' | 'you' | 'tips' | 'host'; gone?: boolean }

/** The Auto-route switch as stored, and when it was last changed (epoch ms; 0 for the first value). A note that came before then is not sent on its own. */
export type Route = { on: boolean; since: number }

/** The session's notes, oldest first, and whether a note may still take a turn of its own before the person next speaks. */
export type Notes = { list: Note[]; free: boolean }

/** The pane's own state: where the focus ring is (0 nothing, 1 the field, 2 a button), the open section (0 none, 1 memory, 2 log, 4 heads-ups, 5 help; 1 on the strip only; 3 was Watch and reads as none), why the last Send or withdrawal was not saved ('' when it was), the lines it was about, whether it was a withdrawal, the selected thought or note, what the last copy did, and whether the clipboard is offered for it. */
export type View = { ring: 0 | 1 | 2; expand: number; failed: string; refusedLines?: string[]; refusedWithdraw?: boolean; pick?: string; said?: string; copy?: boolean }

declare module 'claude-code' {
  interface PluginState {
    'binnacle-hud': { view: View; typed: string; log: Thought[]; failed: Saved[]; memory: Saved[]; approved: Approved | null; delivered: Delivered | null; notes: Notes; fromStart: boolean }
    // Filed under a note's key; under its line and a space, a copy for a HUD that knows no keys; under the line alone, by an older Tips Anywhere.
    'tips-anywhere': { outcomes: Record<string, 'handed' | 'dismissed'> }
  }
}
