import { reactive, ref, watch } from "vue";

/** The conversation's text box: Noisy Studio is audio first, so it starts as an
 * icon; whether it is open is remembered per conversation (Krzysztof,
 * 2026-12-11 - e.g. to ask an agent quietly during a meeting). */
const STORAGE_KEY = "noisy.layout.textComposerOpen";

function storedOpen(): string[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "[]");
    return Array.isArray(saved) ? saved.filter((agent): agent is string => typeof agent === "string") : [];
  } catch { return []; }
}

// One per window, shared by every mount: the open conversations, and the
// unsent text of each - a draft survives switching to another conversation.
const openAgents = ref<string[]>(storedOpen());
const drafts = reactive<Record<string, string>>({});
watch(openAgents, (value) => {
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(value)); } catch { /* this session only */ }
});

export function useTextComposer() {
  return {
    isOpen: (agent: string) => openAgents.value.includes(agent),
    setOpen(agent: string, open: boolean) {
      const others = openAgents.value.filter((a) => a !== agent);
      openAgents.value = open ? [...others, agent] : others;
    },
    drafts,
  };
}
