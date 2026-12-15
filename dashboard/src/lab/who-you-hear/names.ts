/* The middle mode's name, as every word the UI says about it: the switch,
 * the list's section, the verbs on a row, the pane's line. "Stage" is D's
 * and stays reserved for a future mode where agents hear each other; the
 * E stories switch among the candidates (2026-12-15). */

export interface ModeName {
  id: string; // the story arg
  label: string; // the switch segment
  heading: string; // the list's section on top
  add: string; // row action, pane button, picker title
  remove: string; // row action, pane button, ✕ title
  on: string; // in the set, lower case: tooltips; the pane capitalises it
  left: string; // not in the set; tooltips and the pane's "heard via the mic" line
}

const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);
/** The pane's line for a conversation in the set. */
export const inSetLine = (name: ModeName) => capital(name.on);
/** The pane's line for a conversation heard only because the mic is there. */
export const viaMicLine = (name: ModeName) => `${capital(name.left)} · heard via the mic`;
/** The row's tooltip on its remove action. */
export const leaveTitle = (name: ModeName, mic: boolean) => `${capital(name.left)} - ${mic ? "still heard while the mic is here" : "it waits again"}`;

export const STAGE: ModeName = {
  id: "stage", label: "Stage", heading: "On stage", add: "Bring on stage", remove: "Leave stage", on: "on stage", left: "off stage",
};

export const CANDIDATES: ModeName[] = [
  { id: "picked", label: "Picked", heading: "Picked", add: "Pick", remove: "Unpick", on: "picked", left: "not picked" },
  { id: "earshot", label: "Earshot", heading: "In earshot", add: "Keep in earshot", remove: "Out of earshot", on: "in earshot", left: "out of earshot" },
  { id: "pinned", label: "Pinned", heading: "Pinned", add: "Pin", remove: "Unpin", on: "pinned", left: "not pinned" },
  { id: "shortlist", label: "Shortlist", heading: "Shortlist", add: "Shortlist", remove: "Take off", on: "on the shortlist", left: "not on the shortlist" },
  { id: "tuned-in", label: "Tuned in", heading: "Tuned in", add: "Tune in", remove: "Tune out", on: "tuned in", left: "not tuned in" },
  { id: "following", label: "Following", heading: "Following", add: "Follow", remove: "Unfollow", on: "followed", left: "not followed" },
];

export const nameById = (id: string): ModeName => CANDIDATES.find((name) => name.id === id) ?? STAGE;
