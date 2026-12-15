import { computed, reactive, ref, watch, type Ref } from "vue";
import { getCharacter, setCharacter } from "../api/client";
import { canonicalCharacter } from "../character";
import type { Character, DaemonStatus } from "../types";
import type { Intents } from "./useIntents";

type Patch = Partial<Character>;

/** One character per conversation. Only snapshots (or the legacy GET)
 * populate the cache. Pending edits never get cached as confirmed. */
export function conversationCharacter(
  selected: Ref<string | null>,
  initial: Character | null,
  cache: (value: Character) => void,
  reportError: (message: string) => void,
  intents: Intents,
) {
  const legacy = reactive(new Map<string, Character>());
  const reading = new Map<string, symbol>();
  const errors = reactive(new Map<string, string>());
  const seed = ref(initial);
  const prefix = (agent: string) => `character:${agent}:`;
  const pending = computed(() => !!selected.value && intents.hasPrefix(prefix(selected.value)));
  const error = computed(() => errors.get(selected.value ?? "") ?? "");
  const character = computed(() => {
    const agent = selected.value;
    if (!agent) return seed.value;
    const value = intents.status.value?.agent_characters?.[agent] ?? legacy.get(agent);
    return value ? canonicalCharacter(value) : null;
  });
  watch([character, pending], ([value, saving]) => {
    if (value && !saving) cache(value);
  });

  function apply(status: DaemonStatus) {
    seed.value = null;
    for (const agent of Object.keys(status.agent_characters ?? {})) {
      reading.delete(agent);
      legacy.delete(agent);
    }
    const agent = selected.value;
    if (!agent || status.agent_characters?.[agent] || reading.has(agent)) return;
    const voice = status.agent_voices?.[agent];
    if (legacy.has(agent) && (!voice || legacy.get(agent)?.voice === voice)) return;
    const token = Symbol();
    reading.set(agent, token);
    getCharacter(agent).then(value => {
      if (reading.get(agent) === token) legacy.set(agent, value);
    }).catch(() => {
      if (reading.get(agent) !== token || errors.has(agent)) return;
      const message = "Could not load character settings.";
      errors.set(agent, message);
      reportError(message);
    }).finally(() => {
      if (reading.get(agent) === token) reading.delete(agent);
    });
  }

  function change(patch: Patch) {
    const agent = selected.value;
    if (!agent || !character.value) return;
    errors.delete(agent);
    for (const field of Object.keys(patch) as (keyof Character)[]) {
      const value = patch[field];
      const key = prefix(agent) + field;
      void intents.run({
        key, group: prefix(agent), label: field === "voice" ? "Voice" : "Character",
        policy: "queue", kind: "character_save_error",
        preview: s => {
          const base = s.agent_characters?.[agent] ?? legacy.get(agent);
          return base ? { agent_characters: { ...s.agent_characters, [agent]: { ...base, [field]: value } } } : {};
        },
        send: async () => {
          await setCharacter({ [field]: value, agent });
          if (!intents.replica.value?.agent_characters) legacy.set(agent, await getCharacter(agent));
        },
        confirms: s => (s.agent_characters?.[agent] ?? legacy.get(agent))?.[field] === value,
        onFailure: detail => errors.set(agent, `Could not save character settings: ${detail}`),
      });
    }
  }

  return { character, pending, error, apply, change };
}
