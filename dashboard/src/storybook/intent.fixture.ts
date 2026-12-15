import { provide, ref } from "vue";
import { createIntents, intentKey } from "../composables/useIntents";
import IntentTicker from "../components/IntentTicker.vue";

/** Hold a command open or refuse it before reaching even the fixture API. */
export function intentStory(outcome: "pending" | "refused") {
  return (story: () => unknown) => ({
    components: { story, IntentTicker },
    setup() {
      const offline = ref(outcome === "refused");
      const intents = createIntents(ref(null), offline, () => {}, () => {});
      if (!offline.value) {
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
