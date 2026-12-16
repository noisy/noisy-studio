import * as api from "../api/client";
import { changedPins, previewPin } from "../pinned";
import type { Intents } from "./useIntents";

export function conversationActions(intents: Intents) {
  function reorderAgents(order: string[]) {
    return intents.run({
      key: "order", label: "Tab order", policy: "queue",
      send: () => api.reorderAgents(order),
      preview: s => {
        const agents_meta = { ...s.agents_meta };
        order.forEach((name, manual_pos) => {
          if (agents_meta[name]) agents_meta[name] = { ...agents_meta[name], manual_pos };
        });
        return { agents_meta };
      },
      confirms: s => order.every((name, i) => s.agents_meta?.[name]?.manual_pos === i),
    });
  }

  function settle(name: string, until?: number) {
    return intents.run({
      key: `tab:${name}`, policy: "refuse",
      label: until === undefined ? "Settle conversation" : "Snooze conversation",
      kind: until === undefined ? "tab_close_failed" : "tab_snooze_failed",
      send: () => until === undefined ? api.dismissAgent(name) : api.snoozeAgent(name, until),
      confirms: s => !(name in s.agents),
    });
  }

  function restoreAgent(name: string) {
    return intents.run({
      key: `tab:${name}`, policy: "refuse", label: "Restore conversation", kind: "tab_restore_failed",
      send: () => api.restoreAgent(name), confirms: s => name in s.agents,
    });
  }

  async function setTalkKey(name: string, chord: string) {
    let desired = chord;
    let problem = "";
    const ok = await intents.run({
      key: `talk-key:${name}`, label: "Conversation shortcut", policy: "queue",
      preview: s => {
        const meta = s.agents_meta?.[name];
        return meta ? { agents_meta: { ...s.agents_meta, [name]: { ...meta, talk_key: desired || null } } } : {};
      },
      send: async () => {
        const result = await api.setConversationHotkey(name, chord);
        if (result.problem && result.problem.kind !== "system") {
          problem = result.problem.detail;
          throw new Error(problem);
        }
        desired = result.talk_key ?? "";
      },
      confirms: s => (s.agents_meta?.[name]?.talk_key ?? "") === desired,
    });
    return ok ? null : problem || "Could not confirm the shortcut. Try again.";
  }

  // Pin or unpin: idempotent, so it queues while the voice service is away.
  // The preview shows it at once; a snapshot confirms it; a refusal (a
  // conversation muted by hand) is reported like any failed command.
  function setPinned(name: string, pinned: boolean, before?: string | null) {
    return intents.run({
      key: `pin:${name}`, label: pinned ? "Pin conversation" : "Unpin conversation", policy: "queue",
      send: () => api.setAgentPinned(name, pinned, before),
      preview: s => previewPin(s, name, pinned, before),
      confirms: s => !!s.pinned_agents?.includes(name) === pinned
        && (before === undefined || changedPins(s.pinned_agents ?? [], name, pinned, before).every((kept, i) => kept === s.pinned_agents?.[i])),
      failure: reason => {
        const code = (reason as { status?: number })?.status;
        if (code === 409) return "A muted conversation cannot be pinned. Unmute it first.";
        if (code === 503) return "Could not save the pinned conversations. Check storage and retry.";
        return `Could not ${pinned ? "pin" : "unpin"} the conversation. Check the list and retry.`;
      },
    });
  }

  return { reorderAgents, pinAgent: (name: string, before?: string | null) => setPinned(name, true, before), unpinAgent: (name: string) => setPinned(name, false), dismissAgent: (name: string) => settle(name), snoozeAgent: settle, restoreAgent, setTalkKey };
}
