/** App Check tokens from the website's hidden bridge page (see frontend/website/src/appcheck-bridge.ts). */
import type { AppCheckToken } from "firebase/app-check";

let frame: Promise<HTMLIFrameElement> | undefined;
let nextId = 0;

function load(src: string) {
  return (frame ??= new Promise((resolve) => {
    const el = document.createElement("iframe");
    el.hidden = true;
    el.src = src;
    el.onload = () => resolve(el);
    document.body.append(el);
  }));
}

export async function bridgeToken(websiteUrl: string): Promise<AppCheckToken> {
  const origin = new URL(websiteUrl).origin;
  const el = await load(`${origin}/appcheck-bridge.html`);
  const id = ++nextId;
  return new Promise((resolve, reject) => {
    const done = () => (removeEventListener("message", onMessage), clearTimeout(timer));
    const onMessage = (e: MessageEvent) => {
      if (e.origin !== origin || e.source !== el.contentWindow || e.data?.type !== "appcheck:token" || e.data.id !== id) return;
      done();
      if (e.data.token) resolve({ token: e.data.token, expireTimeMillis: e.data.expireTimeMillis });
      else reject(new Error(e.data.error));
    };
    const timer = setTimeout(() => {
      done();
      el.remove();
      frame = undefined; // offline or blocked: load a fresh frame next time
      reject(new Error("App Check bridge timed out"));
    }, 15_000);
    addEventListener("message", onMessage);
    el.contentWindow!.postMessage({ type: "appcheck:get", id }, origin);
  });
}
