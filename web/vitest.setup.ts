import "@testing-library/jest-dom/vitest";
import "fake-indexeddb/auto";

import { server } from "./tests/server";

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));

afterEach(async () => {
  server.resetHandlers();
  localStorage.clear();
  await new Promise<void>((resolve) => {
    const request = indexedDB.deleteDatabase("hd-interview");
    request.onsuccess = () => resolve();
    request.onerror = () => resolve();
    request.onblocked = () => resolve();
  });
});

afterAll(() => server.close());
