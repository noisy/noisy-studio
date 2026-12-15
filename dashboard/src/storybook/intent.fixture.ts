import { provide, ref } from "vue";
import { createIntents, intentKey } from "../composables/useIntents";
import IntentTicker from "../components/IntentTicker.vue";

/** Hold a command open, refuse it before reaching even the fixture API, or
 * let the fixture accept it while no snapshot ever arrives (a stalled stream).
 * The corner notice shows pending labels; an inline form's refusal stays in
 * the form (and the footer ticker in the app), never in the notice. */
export function intentStory(outcome: "pending" | "refused" | "unconfirmed") {
  return (story: () => unknown) => ({
    components: { story, IntentTicker },
    setup() {
      const offline = ref(outcome === "refused");
      const intents = createIntents(ref(null), offline, () => {}, () => {});
      if (outcome === "pending") {
        const request = intents.request;
        intents.request = label => request(label, () => new Promise(() => {}));
      }
      provide(intentKey, intents);
      return { intents, offline };
    },
    template: `<story /><IntentTicker :labels="intents.labels.value" :offline="offline"
      :failure="intents.failure.value" @dismiss="intents.failure.value = ''" />`,
  });
}
