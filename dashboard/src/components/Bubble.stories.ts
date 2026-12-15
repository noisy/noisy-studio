import type { Meta, StoryObj } from "@storybook/vue3";
import type { Utterance } from "../types";
import AgentBubble from "./AgentBubble.vue";
import FeedRow from "./FeedRow.vue";
import UserBubble from "./UserBubble.vue";
import Bubble from "./Bubble.vue";
import ThemeScope from "./ThemeScope.vue";
import { presetById } from "../theme/presets";

const meta: Meta = { title: "Dashboard/Bubble" };
export default meta;

function utterance(overrides: Partial<Utterance>): Utterance {
  return {
    id: 1,
    role: "user",
    status: "delivered to Claude",
    text: "Okej, odpal deploy na staging i daj znać jak skończy.",
    detail: "STT 0.9 s · 6.4 s AUDIO",
    cost_usd: 0.0004,
    agent: null,
    started_at: Date.now() / 1000,
    updated_at: Date.now() / 1000,
    committed_at: Date.now() / 1000,
    ...overrides,
  };
}

const feedStyle = "display:flex; flex-direction:column; gap:12px; max-width:720px";

export const Recording: StoryObj = {
  render: () => ({
    components: { UserBubble },
    setup: () => ({ u: utterance({ status: "recording…", text: "No dobra, to teraz przejdźmy do refaktoru", cost_usd: 0 }) }),
    template: `<div style="${feedStyle}"><UserBubble :utterance="u" /></div>`,
  }),
};

/** The ✕ from the first second (#27): recording, recognized, awaiting the
 * agent, delivered. One slot just left of the time: the ✕ does not slide
 * as the status changes under it, the header keeps its height, and the
 * time stays flush right when it goes. */
export const CancelFromTheFirstSecond: StoryObj = {
  render: () => ({
    components: { UserBubble },
    setup: () => ({ cards: [
      utterance({ id: 1, status: "recording…", text: "No dobra, to teraz przejdźmy", cost_usd: 0 }),
      utterance({ id: 2, status: "transcribing (live)…", text: "No dobra, to teraz przejdźmy do refaktoru", cost_usd: 0 }),
      utterance({ id: 3, status: "ready — awaiting pickup" }),
      utterance({ id: 4, status: "delivered to Claude" }),
    ] }),
    template: `<div style="${feedStyle}"><UserBubble v-for="u in cards" :key="u.id" :utterance="u" /></div>`,
  }),
};

export const Delivered: StoryObj = {
  render: () => ({
    components: { UserBubble },
    setup: () => ({ u: utterance({ status: "Sent to the assistant", status_coded_text: "Sent to the assistant", status_code: "delivered" }) }),
    template: `<div style="${feedStyle}"><UserBubble :utterance="u" /></div>`,
  }),
};

export const ClaudeSynthesizing: StoryObj = {
  render: () => ({
    components: { AgentBubble },
    setup: () => ({
      u: utterance({ role: "claude", status: "synthesizing (Grok TTS)…", text: "", cost_usd: 0 }),
    }),
    template: `<div style="${feedStyle}"><AgentBubble :utterance="u" /></div>`,
  }),
};

export const ClaudePlayed: StoryObj = {
  render: () => ({
    components: { AgentBubble },
    setup: () => ({
      u: utterance({
        role: "claude",
        status: "Finished speaking", status_coded_text: "Finished speaking", status_code: "played",
        text: "[altair] „Pipeline #48210 passed — 214 tests green.”",
        detail: "streaming from Grok TTS",
        cost_usd: 0.0038,
      }),
    }),
    template: `<div style="${feedStyle}"><AgentBubble :utterance="u" /></div>`,
  }),
};


export const SubagentPortraitLuna: StoryObj = {
  render: () => ({
    components: { AgentBubble },
    setup: () => ({
      u: utterance({
        role: "claude",
        status: "played",
        speaker: "researcher",
        voice: "luna",
        text: "Findings: three of the five endpoints lack rate limiting.",
        detail: "streaming from Grok TTS",
        cost_usd: 0.0034,
      }),
    }),
    template: `<div style="${feedStyle}"><AgentBubble :utterance="u" /></div>`,
  }),
};

/** Chat-platform tints: the speaker's bubble carries its platform's brand
 *  color - Twitch purple, YouTube red - while plain subagents stay green. */
export const ChatTwitchPurple: StoryObj = {
  render: () => ({
    components: { AgentBubble },
    setup: () => ({
      u: utterance({
        role: "claude",
        status: "played",
        speaker: "xfuroo",
        voice: "eve",
        text: "gg, the widget looks way better today",
        cost_usd: 0.0021,
      }),
    }),
    template: `<div style="${feedStyle}"><AgentBubble :utterance="u" tint="purple" label="Twitch · xfuroo" /></div>`,
  }),
};

export const ChatModeratorNormal: StoryObj = {
  render: () => ({
    components: { AgentBubble },
    setup: () => ({
      u: utterance({
        role: "claude",
        status: "played",
        speaker: "luna",
        voice: "luna",
        text: "Reading the chat: three greetings and one question about the widget.",
        cost_usd: 0.003,
      }),
    }),
    template: `<div style="${feedStyle}"><AgentBubble :utterance="u" tint="normal" label="Luna - chat agent" /></div>`,
  }),
};

export const ChatYouTubeRed: StoryObj = {
  render: () => ({
    components: { AgentBubble },
    setup: () => ({
      u: utterance({
        role: "claude",
        status: "played",
        speaker: "DevWatcher42",
        voice: "atlas",
        text: "first! greetings from the red side",
        cost_usd: 0.0021,
      }),
    }),
    template: `<div style="${feedStyle}"><AgentBubble :utterance="u" tint="red" label="YouTube · DevWatcher42" /></div>`,
  }),
};

export const SubagentPortraitAltair: StoryObj = {
  render: () => ({
    components: { AgentBubble },
    setup: () => ({
      u: utterance({
        role: "claude",
        status: "played",
        speaker: "reviewer",
        voice: "altair",
        text: "Review done - two blocking comments, rest is clean.",
        detail: "streaming from Grok TTS",
        cost_usd: 0.0029,
      }),
    }),
    template: `<div style="${feedStyle}"><AgentBubble :utterance="u" /></div>`,
  }),
};

export const ClaudePlaying: StoryObj = {
  render: () => ({
    components: { AgentBubble },
    setup: () => ({
      u: utterance({
        role: "claude",
        status: "played",
        text: "Playback in progress - you can pause me mid-sentence or skip the rest entirely.",
        detail: "streaming from Grok TTS",
        cost_usd: 0.0031,
      }),
    }),
    template: `<div style="${feedStyle}"><AgentBubble :utterance="u" :playing="true" /></div>`,
  }),
};

export const ClaudePaused: StoryObj = {
  render: () => ({
    components: { AgentBubble },
    setup: () => ({
      u: utterance({
        role: "claude",
        status: "played",
        text: "Paused mid-utterance - resume picks up right where we stopped.",
        detail: "streaming from Grok TTS",
        cost_usd: 0.0031,
      }),
    }),
    template: `<div style="${feedStyle}"><AgentBubble :utterance="u" :playing="true" :paused="true" /></div>`,
  }),
};

/** When a message was said, relative to now ("just now", "5 min ago", "3 h ago", "2 d ago",
 * then the date); hover the time for the full date and time. */
export const WhenSaid: StoryObj = {
  render: () => ({
    components: { UserBubble, AgentBubble },
    setup: () => {
      const now = Date.now() / 1000;
      const ages = [20, 5 * 60, 3 * 3600, 2 * 86400, 40 * 86400];
      return { rows: ages.map((age, i) => utterance({ id: i + 1, role: i % 2 ? "claude" : "user", status: i % 2 ? "played" : "delivered to Claude", started_at: now - age })) };
    },
    template: `<div style="${feedStyle}"><template v-for="u in rows" :key="u.id"><UserBubble v-if="u.role === 'user'" :utterance="u" /><AgentBubble v-else :utterance="u" /></template></div>`,
  }),
};

/** What the real-time model sent the reasoning model on your behalf - a forwarded question, a
 * request for context, a batch of live talk: not bubbles but one-line event rows on its side
 * (right); click a row for the full instruction. Between them, ordinary bubbles for scale. */
export const RealtimeActions: StoryObj = {
  render: () => ({
    components: { FeedRow },
    setup: () => ({
      rows: [
        utterance({ id: 1, text: "Jak działa parkowanie sesji?" }),
        utterance({ id: 2, text: "[REAL-TIME MODEL] Krzysztof rozmawia teraz głosowo z real-time modelem, który zna tę rozmowę. Real-time model przekazuje w jego imieniu: «Krzysztof chce, żeby wiadomości przekazywane przez real-time model były zdarzeniami po prawej, a nie dymkami.». Sprawdź w kodzie lub na dysku, jeśli trzeba, i odpowiedz przez speak: konkretnie, z faktami, do około sześciu zdań." }),
        utterance({ id: 3, text: "[REAL-TIME MODEL] Real-time model, z którym Krzysztof rozmawia głosowo, prosi o kontekst: «integracja real-time z interfejsem». Nie odpowiadaj przez speak. Przekaż mu potrzebne pliki narzędziem brief_realtime." }),
        utterance({ id: 4, text: "[REAL-TIME MODEL] Zapis rozmowy na żywo od ostatniej aktualizacji - nie odpowiadaj na każde zdanie:\nKrzysztof: jak działa parkowanie?\nReal-time: sesja przestaje słuchać." }),
        utterance({ id: 5, role: "claude", status: "played — voiced by real-time", agent_label: "Agent", text: "Zaparkowana sesja nie słucha i nie mówi. Odpowiedzi czekają, aż wrócisz." }),
      ],
    }),
    template: `<div style="${feedStyle}"><FeedRow v-for="u in rows" :key="u.id" :utterance="u" /></div>`,
  }),
};

/** A reasoning-model answer a real-time session voices in its own words: folded to its first
 * sentence (the screen shows what was said aloud, not a second copy) - click for the full answer. */
export const AnswerVoicedByRealTime: StoryObj = {
  render: () => ({
    components: { AgentBubble },
    setup: () => ({
      rows: [
        utterance({ id: 1, role: "claude", status: "played — voiced by real-time", agent_label: "Agent", text: "Audyt zahardkodowanych polskich tekstów zleciłem osobnemu agentowi. Raport powie, gdzie co jest, co lokalizować, a co może zostać po polsku." }),
        utterance({ id: 2, role: "claude", status: "queued — waiting for real-time", agent_label: "Agent", text: "Rozdzielone End silence jest gotowe. Auto ma domyślnie 2 s, real-time 0,5 s z zerem do testów." }),
      ],
    }),
    template: `<div style="${feedStyle}"><AgentBubble v-for="u in rows" :key="u.id" :utterance="u" /></div>`,
  }),
};

/** Each speaker's bubble wears its theme: tinted, paper or solid. On a paper
 *  or solid bubble the ink and every status chip take shades computed to
 *  read on that fill (green still green, only darker). A guest speaking
 *  through the agent keeps the page's ink, even beside a solid agent bubble.
 *  Left to right: Hearth (you on paper), Signal (you solid lime), Lift with
 *  the agent solid magenta, Daylight with you solid blue. */
export const Fills: StoryObj = {
  render: () => ({
    components: { Bubble, ThemeScope },
    setup: () => {
      const values = (id: string) => presetById(id)!.values;
      const frames = [
        { name: "Hearth", theme: values("hearth") },
        { name: "Signal", theme: values("signal") },
        { name: "Lift, agent solid", theme: { ...values("lift"), agent: { accent: "#ff6ec7", bubble: "solid", strength: 0 } } },
        { name: "Daylight, you solid", theme: { ...values("daylight"), you: { accent: "#1d63c4", bubble: "solid", strength: 0 } } },
      ];
      const you = [["done", "delivered"], ["rec", "recording"], ["fail", "failed"]];
      const agent = [["spoken", "spoken"], ["work", "synthesizing"], ["warn", "not delivered"]];
      return { frames, you, agent };
    },
    template: `<div style="display:grid;grid-template-columns:repeat(4, 380px);width:max-content">
      <ThemeScope v-for="f in frames" :key="f.name" :theme="f.theme" style="padding:16px;display:flex;flex-direction:column;gap:10px">
        <h3 style="margin:0;font:600 13px var(--sans)">{{ f.name }}</h3>
        <Bubble v-for="[kind, label] in you" :key="kind" side="left" accent="amber" who="YOU" text="Ship it when the **tests** pass, and keep \`main\` green." :status-kind="kind" :status-label="label" time="2m" detail="STT 0.9 s" cost="$0.0004" cancelable />
        <Bubble v-for="[kind, label] in agent" :key="kind" side="right" accent="violet" who="Agent" voice="lux" text="Both tests pass. The fix is ready." :status-kind="kind" :status-label="label" time="1m" detail="TTS 1.2 s" cost="$0.0031" replayable />
        <Bubble side="right" accent="violet" who="viewer · twitch" variant="guest" tint="purple" text="nice colours!" status-kind="off" status-label="" time="now" />
      </ThemeScope>
    </div>`,
  }),
};

// A long message in parts (#38): a part still followed by more wears its
// tag in the header; a finished message stacks its parts under one header,
// a part whose status differs from the header's naming its own.
export const MessageInParts: StoryObj = {
  render: () => ({
    components: { UserBubble },
    setup: () => {
      const first = utterance({ id: 1, message_id: 1, part: 1, final: false, text: "So the plan for the billing module: split the invoice builder from the tax rules first.", duration_s: 170 });
      const last = utterance({ id: 2, message_id: 1, part: 2, final: true, status: "ready — awaiting pickup", text: "And keep the old endpoint alive until the mobile app ships.", duration_s: 9.6 });
      return { first, last, parts: [first, last] };
    },
    template: `<div style="${feedStyle}"><UserBubble :utterance="first" /><UserBubble :utterance="last" :parts="parts" /></div>`,
  }),
};
