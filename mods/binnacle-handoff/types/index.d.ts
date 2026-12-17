// What one handoff is tied to. `id` is new for every /handoff, and `session` is
// the conversation it was typed in, so a late callback cannot act on another.
export type Handoff = { id: string; session: string; before: string[] }

// `digest` and `untracked` are fingerprints: of the packet im-down accepted, and
// of the files in no commit when the person was asked.
export type Ready = Handoff & { kind: 'ready'; path: string; digest: string; untracked: string; isOffered: boolean }

// idle: nothing under way. writing: im-down was asked for a packet, and `before`
// names the packets that stood then. ready: im-down's own validator accepted a
// new one. swapping: the person's answer is spent, so nothing can use it twice.
export type Phase = { kind: 'idle' } | (Handoff & { kind: 'writing' }) | Ready | { kind: 'swapping'; from: Ready }

declare module 'claude-code' {
  interface PluginState {
    'binnacle-handoff': {
      phase: Phase
    }
  }
}
