/**
 * Hidden page the extension's side panel embeds to get reCAPTCHA Enterprise App Check tokens:
 * MV3 forbids remote scripts in extension pages, so reCAPTCHA has to run on a web origin.
 * It answers only the ThreadNews extension (ID fixed by the manifest `key`).
 */
import { firebaseOptionsFromEnv } from "@threadnews/shared/firebase";
import { initializeApp } from "firebase/app";
import { getLimitedUseToken, initializeAppCheck, ReCaptchaEnterpriseProvider } from "firebase/app-check";

const EXTENSION_ORIGIN = "chrome-extension://jkemlohoabppeblpfaimplefhifngjjo";

const env = import.meta.env;
if (env.DEV) (globalThis as { FIREBASE_APPCHECK_DEBUG_TOKEN?: string | boolean }).FIREBASE_APPCHECK_DEBUG_TOKEN = env.VITE_APPCHECK_DEBUG_TOKEN || true;
const app = initializeApp(firebaseOptionsFromEnv(env, "VITE_")!);
const appCheck = initializeAppCheck(app, { provider: new ReCaptchaEnterpriseProvider(env.VITE_RECAPTCHA_SITE_KEY) });
let last: { token: string; expireTimeMillis: number } | undefined;

addEventListener("message", async (e) => {
  if (e.origin !== EXTENSION_ORIGIN || e.source !== parent || e.data?.type !== "appcheck:get") return;
  const reply = (body: object) => parent.postMessage({ type: "appcheck:token", id: e.data.id, ...body }, EXTENSION_ORIGIN);
  try {
    // CustomProvider can't say whether the caller wants a limited-use token, so always mint a fresh one:
    // a cached token would be reused across AI Logic calls ("Reused token" in App Check metrics).
    // Regular callers only ask again near expiry (token TTL 1 h), so this costs ~1 assessment per AI call + 1/h.
    const { token } = await getLimitedUseToken(appCheck);
    // The SDK doesn't expose the expiry; read it from the token (a JWT).
    const { exp } = JSON.parse(atob(token.split(".")[1]!.replace(/-/g, "+").replace(/_/g, "/"))) as { exp: number };
    last = { token, expireTimeMillis: exp * 1000 };
    reply(last);
  } catch (err) {
    // reCAPTCHA failed or the SDK is in its 24 h backoff after a 403: hand out the last token while it's valid
    // (a reuse, allowed while replay protection is off) rather than cutting the extension off.
    if (last && last.expireTimeMillis > Date.now() + 60_000) reply(last);
    else reply({ error: String(err) });
  }
});
