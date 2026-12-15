import { mount } from "@vue/test-utils";
import { expect, it, vi } from "vitest";
import { defineComponent, ref, shallowRef } from "vue";
import { scheduleShutdown } from "../api/client";
import type { DaemonStatus } from "../types";
import { createIntents } from "./useIntents";
import { useServiceControls } from "./useServiceControls";

vi.mock("../api/client", () => ({
  scheduleShutdown: vi.fn(), postponeShutdown: vi.fn(), cancelShutdown: vi.fn(),
  requestHotkeyPermission: vi.fn(), requestDictationPermission: vi.fn(),
}));

function controls(shutdownAt: number) {
  const replica = shallowRef<DaemonStatus>({ shutdown_at: shutdownAt } as DaemonStatus);
  const intents = createIntents(replica, ref(false), vi.fn(), vi.fn());
  let service!: ReturnType<typeof useServiceControls>;
  mount(defineComponent({ setup() { service = useServiceControls(intents); return () => null; } }));
  return { replica, service, show: (at?: number) => { replica.value = { shutdown_at: at } as DaemonStatus; } };
}

it("keeps an accepted restart acknowledged until the daemon goes away", async () => {
  vi.mocked(scheduleShutdown).mockResolvedValueOnce({ shutdown_at: 900 });
  const { service, show } = controls(1000);
  const reply = service.shutdown("Restart");
  const onClick = service.restarting.value;
  await reply;
  // The daemon waits for idle; its stream may close before showing 900.
  const afterReply = [service.restarting.value, service.shutdownPending.value];
  show(900);
  const acceptedDeadline = service.restarting.value;
  show(undefined); // the restarted daemon has no restart scheduled

  expect([onClick, ...afterReply, acceptedDeadline, service.restarting.value]).toEqual([true, true, false, true, false]);
});

it("lets go of the acknowledgement when the restart is postponed elsewhere or refused", async () => {
  vi.mocked(scheduleShutdown).mockResolvedValueOnce({ shutdown_at: 900 });
  const { service, show } = controls(1000);
  await service.shutdown("Restart");
  show(960);
  const postponed = service.restarting.value;
  vi.mocked(scheduleShutdown).mockRejectedValueOnce(new Error("HTTP 500"));
  await service.shutdown("Restart");

  expect([postponed, service.restarting.value]).toEqual([false, false]);
});
