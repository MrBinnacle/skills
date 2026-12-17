// idle: nothing under way. writing: im-down was asked for a packet, and
// `before` names the packets that stood then, so an old one is never offered.
export type Phase = { kind: 'idle' } | { kind: 'writing'; before: string[] } | { kind: 'ready'; path: string }

declare module 'claude-code' {
  interface PluginState {
    'binnacle-handoff': {
      phase: Phase
    }
  }
}
