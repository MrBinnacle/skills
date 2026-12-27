// `key` is the id of the turn it was offered on; absent when the side agent gave none, or an older version kept it.
// `spaced` is the line with the spacing it came with, when `line` had to close a gap.
export type Tip = { key?: string; line: string; spaced?: string; explanation: string }

// What the person did with a heads-up. `outcomes` files it under the key and, for an older Binnacle HUD, under the line and a
// space; under the line alone when it has no key. The other lists hold the key, or the line when there is none.
export type Outcome = 'handed' | 'dismissed'

declare module 'claude-code' {
  interface PluginState {
    'tips-anywhere': {
      tip: Tip | null
      outcomes: Record<string, Outcome>
      expanded: string[]
      asked: string[]
      shown: string[]
    }
    // What Binnacle HUD keeps for the same notes, read only.
    'binnacle-hud': { notes: { list: { key?: string; line: string; how: string; gone?: boolean }[] } }
  }
}
