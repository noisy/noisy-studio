<script setup lang="ts">
/** Type to the conversation's agent instead of speaking - audio stays first,
 * so the box starts as an icon and opens per conversation. Enter sends,
 * Shift+Enter breaks the line; the text reaches the agent the way speech
 * does (POST /conversation-message). */
import { computed, inject, nextTick, reactive, ref, watch } from "vue";
import { intentKey, useIntentRequest } from "../composables/useIntents";
import { sendConversationMessage } from "../api/client";
import { useTextComposer } from "../composables/useTextComposer";

const props = defineProps<{ agent: string; disabled?: boolean }>();
const { isOpen, setOpen, drafts } = useTextComposer();
const command = useIntentRequest();
const intents = inject(intentKey, null);

// Two lines to start (Krzysztof, 2026-12-11: one looked cramped), growing to six.
const MIN_ROWS = 2;
const MAX_ROWS = 6;
const open = computed(() => isOpen(props.agent));
const text = computed({ get: () => drafts[props.agent] ?? "", set: (value: string) => { drafts[props.agent] = value; } });
const sending = ref(false);
const failed = ref(false);
// The daemon's receipt (an utterance id) means the message was accepted: the
// draft clears so a resend cannot duplicate it. Until a snapshot shows the
// message it reads "unconfirmed", never "failed". Kept per conversation.
const unconfirmed = reactive<Record<string, number>>({});
const shown = (agent: string, id: number) => !!intents?.utterances.value.some(u => u.id === id && u.agent === agent);
// Watch the shallow ref itself: a patch may hand over the same list again.
if (intents) watch(intents.utterances, () => {
  for (const [agent, id] of Object.entries(unconfirmed)) if (shown(agent, id)) delete unconfirmed[agent];
});
const box = ref<HTMLTextAreaElement | null>(null);
const rows = computed(() => Math.min(MAX_ROWS, Math.max(MIN_ROWS, text.value.split("\n").length)));

async function expand() {
  setOpen(props.agent, true);
  await nextTick();
  box.value?.focus();
}
async function send() {
  const message = text.value.trim();
  if (!message || sending.value || props.disabled) return;
  const agent = props.agent;
  sending.value = true;
  failed.value = false;
  try {
    const { utterance_id: id } = await command("Send message", () => sendConversationMessage(agent, message));
    if (drafts[agent]?.trim() === message) drafts[agent] = "";
    if (shown(agent, id)) delete unconfirmed[agent];
    else unconfirmed[agent] = id;
  } catch {
    failed.value = true; // the text stays, to send again
  } finally {
    sending.value = false;
  }
}
function onKeydown(event: KeyboardEvent) {
  if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
  event.preventDefault();
  void send();
}
</script>

<template>
  <div class="text-composer" :class="{ open }">
    <button v-if="!open" type="button" class="type-toggle" aria-label="Type a message" title="Type instead of speaking - this conversation keeps the box open" @click="expand">
      <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M4 7V5h16v2" /><path d="M9 19h6" /><path d="M12 5v14" />
      </svg>
    </button>
    <form v-else class="composer" @submit.prevent="send">
      <textarea ref="box" v-model="text" :rows="rows" :disabled="disabled" aria-label="Message to the agent"
        placeholder="Type to the agent - Enter sends, Shift+Enter starts a new line" @keydown="onKeydown" @input="failed = false" />
      <div class="actions">
        <button type="submit" class="send" :disabled="!text.trim() || sending || disabled">{{ sending ? "Sending…" : "Send" }}</button>
        <button type="button" class="close" aria-label="Hide the text box" title="Back to voice only - the text you typed stays" @click="setOpen(agent, false)">×</button>
      </div>
      <p v-if="failed" class="problem" role="alert">Not sent - the voice service did not answer. Your text is kept; send it again.</p>
      <p v-else-if="agent in unconfirmed" class="unconfirmed" role="status">Sent - not in the conversation yet. Check there before sending it again.</p>
    </form>
  </div>
</template>

<style scoped>
.text-composer { flex:none; padding-top:8px; }
.type-toggle { display:inline-flex; align-items:center; justify-content:center; width:28px; height:28px; padding:0; color:var(--muted); background:transparent; border:1px solid var(--line); border-radius:8px; cursor:pointer; }
.type-toggle:hover { color:var(--ink); border-color:var(--line-strong); background:var(--surface-hover); }
.composer { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:6px 8px; align-items:end; }
/* Sunk into the panel: the page's own ground colour, a step darker than the
   panel around it, so the box reads as a field rather than more panel. */
textarea { box-sizing:border-box; width:100%; padding:8px 10px; resize:none; font:13px/1.45 var(--sans); color:var(--ink); background:var(--bg0); border:1px solid var(--line-strong); border-radius:8px; }
textarea:focus { outline:none; border-color:var(--line-strong); }
/* The browser's own placeholder grey fell under 4.5:1 in every theme; muted is checked per theme. */
textarea::placeholder { color:var(--muted); }
.actions { display:flex; gap:6px; align-items:center; }
.send { min-height:36px; padding:0 14px; font:12px var(--sans); color:var(--ink); background:var(--surface-hover); border:1px solid var(--line-strong); border-radius:8px; cursor:pointer; }
.send:disabled { opacity:.5; cursor:default; }
.close { width:28px; height:28px; padding:0; font:16px/1 var(--sans); color:var(--muted); background:transparent; border:0; border-radius:6px; cursor:pointer; }
.close:hover { color:var(--ink); background:var(--surface-hover); }
.problem { grid-column:1 / -1; margin:0; font-size:11px; color:var(--red); }
/* Accepted but not yet seen: degraded-but-working, so amber, never the error red. */
.unconfirmed { grid-column:1 / -1; margin:0; font-size:11px; color:var(--waiting); }
button:focus-visible, textarea:focus-visible { outline:2px solid var(--cyan); outline-offset:2px; }
</style>
