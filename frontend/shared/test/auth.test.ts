import { expect, test } from "vitest";
import { createFirebaseAuthAdapter } from "../src/firebase";

test("getIdToken waits for the first user instead of returning null at startup", async () => {
  let fire: (u: unknown) => void = () => {};
  let current: { getIdToken(): Promise<string> } | null = null;
  const a = createFirebaseAuthAdapter({
    auth: {},
    onAuthStateChanged: (_a: unknown, cb: (u: unknown) => void) => void (fire = cb),
    signInAnonymously: async () => {},
    signOut: async () => {},
    currentUser: () => current,
    signInWithGoogle: async () => {},
  } as never);
  const token = a.getIdToken();
  current = { getIdToken: async () => "tok" };
  fire({ uid: "u1", isAnonymous: true, displayName: null, email: null, photoURL: null, ...current });
  expect(await token).toBe("tok");
});

test("linking a guest to Google publishes the member even though onAuthStateChanged stays silent", async () => {
  let fire: (u: unknown) => void = () => {};
  const guest = { uid: "u1", isAnonymous: true, displayName: null as string | null, email: null, photoURL: null, getIdToken: async () => "t" };
  let current = guest;
  const a = createFirebaseAuthAdapter({
    auth: {},
    onAuthStateChanged: (_a: unknown, cb: (u: unknown) => void) => void (fire = cb),
    signInAnonymously: async () => {},
    signOut: async () => {},
    currentUser: () => current,
    signInWithGoogle: async () => void (current = { ...guest, isAnonymous: false, displayName: "Ada" }),
  } as never);
  const seen: unknown[] = [];
  a.subscribe((u) => seen.push(u));
  fire(guest);
  seen.length = 0;
  await a.signInWithGoogle();
  expect(a.current()).toMatchObject({ uid: "u1", isAnonymous: false, displayName: "Ada" });
  expect(seen).toHaveLength(1);
});

test("no anonymous sign-in until something needs a user (the landing page)", () => {
  let listening = 0;
  const a = createFirebaseAuthAdapter({ auth: {}, onAuthStateChanged: () => void listening++, currentUser: () => null } as never);
  expect(listening).toBe(0);
  a.subscribe(() => {});
  a.subscribe(() => {});
  expect(listening).toBe(1);
});
