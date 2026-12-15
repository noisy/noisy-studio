import { openConversation, settle, type World } from "./model";

export interface Conversation {
  id: string;
  label: string;
  project: string;
  branch: string;
  key: string; // its talk key, shown as the row's key cap
  waited: string; // how long its parked messages have waited (static)
}

// Synthetic: three projects, seven conversations.
export const CONVERSATIONS: Conversation[] = [
  { id: "release", label: "Release checklist", project: "harbor", branch: "release/3.1", key: "F13", waited: "2m" },
  { id: "uploads", label: "Upload retries", project: "harbor", branch: "fix/upload-retry", key: "F14", waited: "6m" },
  { id: "limits", label: "Rate limiter", project: "atlas-api", branch: "feat/rate-limit", key: "F15", waited: "4m" },
  { id: "docs", label: "Endpoint docs", project: "atlas-api", branch: "docs/endpoints", key: "F16", waited: "9m" },
  { id: "ci", label: "Flaky CI job", project: "atlas-api", branch: "ci/cache-keys", key: "F17", waited: "12m" },
  { id: "copy", label: "Welcome copy", project: "notebook", branch: "copy/welcome", key: "F18", waited: "1h" },
  { id: "export", label: "Export to PDF", project: "notebook", branch: "feat/pdf-export", key: "F19", waited: "3m" },
];

export const PROJECTS = [...new Set(CONVERSATIONS.map((c) => c.project))];

/** The same morning in every story: the mic on "Release checklist", which
 *  is speaking; "Rate limiter" has one message, "Flaky CI job" two,
 *  "Export to PDF" one; "Welcome copy" is muted by hand with one held back.
 *  Picked rows hear their messages (they queue), the rest park. */
export function initialWorld(picked: string[] = [], mode: World["mode"] = "focus"): World {
  return settle({
    mode,
    mic: "release",
    picked,
    stage: [],
    muted: ["copy"],
    playing: { id: 1, from: "release" },
    queue: [],
    waiting: { limits: 1, ci: 2, copy: 1, export: 1 },
    nextClipId: 2,
  });
}

/** D's morning: the same messages, Stage on with "Release checklist" (the
 *  mic's, speaking) and "Rate limiter" on stage. `open` opens another
 *  conversation first - the mic follows it. */
export function stageWorld(options: { stage?: string[]; mode?: World["mode"]; open?: string } = {}): World {
  const { stage = ["release", "limits"], mode = "stage", open } = options;
  const world = settle({ ...initialWorld([], mode), stage });
  return open ? openConversation(world, open) : world;
}
