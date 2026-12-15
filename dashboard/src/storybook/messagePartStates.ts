/** A long voice message handed out in parts (#38), at each moment of its
 * life - shared by the ConversationLog stories and spec. */
import type { Utterance } from '../types';

const user = (id: number, fields: Partial<Utterance>): Utterance => ({
  id, role: 'user', status: 'delivered to Claude', text: '', detail: '', cost_usd: 0.0021,
  agent: 'session-1', started_at: 1000 + id, updated_at: 1000 + id, committed_at: 0, ...fields,
});
const reply: Utterance = {
  id: 1, role: 'claude', status: 'played', text: 'Sure - go ahead, I am listening.', detail: '', cost_usd: 0.002,
  agent: 'session-1', started_at: 900, updated_at: 900, committed_at: 900,
};
const firstWords = 'So the plan for the billing module: first we split the invoice builder from the tax rules, then we move the currency handling into its own service, and only after that do we touch the export.';
const lastWords = 'And keep the old endpoint alive until the mobile app has shipped the new client.';

const continuing = { message_id: 2, part: 1, final: false, duration_s: 170 };
export const messagePartStates = {
  /** Part 1 committed at 170 s and still being transcribed; part 2 records. */
  PartInProgress: [
    reply,
    user(2, { ...continuing, status: 'transcribing (Replay)…', detail: '170.0s audio' }),
    user(3, { message_id: 2, part: 2, status: 'recording…', text: '' }),
  ],
  /** Part 1 delivered and marked "continues…"; part 2 still records. */
  Continues: [
    reply,
    user(2, { ...continuing, text: firstWords, detail: '170.0s audio', committed_at: 1172 }),
    user(3, { message_id: 2, part: 2, status: 'transcribing (live)…', text: lastWords.slice(0, 40) }),
  ],
  /** The last part is out of the mic but still transcribed: no stack yet. */
  FinalPartTranscribing: [
    reply,
    user(2, { ...continuing, text: firstWords, detail: '170.0s audio', committed_at: 1172 }),
    user(3, { message_id: 2, part: 2, final: true, status: 'transcribing (Replay)…', text: '' }),
  ],
  /** Finished: both parts stacked under one header at the last part's place. */
  Stacked: [
    reply,
    user(2, { ...continuing, text: firstWords, detail: '170.0s audio', committed_at: 1172 }),
    user(3, { message_id: 2, part: 2, final: true, status: 'ready — awaiting pickup', text: lastWords, detail: '12.4s audio', duration_s: 12.4, committed_at: 1190 }),
  ],
  /** The last part was scratched: part 1 stands alone, no longer "continues…". */
  LastPartScratched: [
    reply,
    user(2, { ...continuing, text: firstWords, detail: '170.0s audio', committed_at: 1172 }),
    user(3, { message_id: 2, part: 2, final: true, status: 'cancelled by you', text: '' }),
  ],
};
