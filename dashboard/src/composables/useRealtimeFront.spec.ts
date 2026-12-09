import { describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import type { DaemonStatus } from "../types";

const setRealtime = vi.fn(() => Promise.resolve());
vi.mock("../api/client", () => ({ setRealtime: (...args: unknown[]) => setRealtime(...(args as [])) }));
const { useRealtimeFront } = await import("./useRealtimeFront");

const statusWith = (fields: Partial<DaemonStatus>) =>
  ref({ realtime_available: true, realtime_agent: "", agent_labels: { a1: "mri", a2: "faktury" }, ...fields } as DaemonStatus);

describe("useRealtimeFront", () => {
  it.each([
    { name: "off", live: "", viewed: "a1", seen: { here: false, elsewhere: "" } },
    { name: "live on the viewed conversation", live: "a1", viewed: "a1", seen: { here: true, elsewhere: "" } },
    { name: "live on another, named by its label", live: "a1", viewed: "a2", seen: { here: false, elsewhere: "mri" } },
  ])("$name", ({ live, viewed, seen }) => {
    const front = useRealtimeFront(statusWith({ realtime_agent: live }), ref(viewed));

    expect({ here: front.here.value, elsewhere: front.elsewhere.value }).toEqual(seen);
  });

  it("is not offered by a build that cannot run it", () => {
    expect(useRealtimeFront(statusWith({ realtime_available: false }), ref("a1")).available.value).toBe(false);
  });

  it("starts on the viewed conversation", async () => {
    await useRealtimeFront(statusWith({}), ref("a2")).start();

    expect(setRealtime).toHaveBeenCalledWith("a2", true);
  });
});
