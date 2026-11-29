/**
 * Hidden page the extension's side panel embeds to get reCAPTCHA Enterprise App Check tokens:
 * MV3 forbids remote scripts in extension pages, so reCAPTCHA has to run on a web origin.
 * It answers only the ThreadNews extension (ID fixed by the manifest `key`).
 */
import { firebaseOptionsFromEnv } from "@threadnews/shared/firebase";
import { initializeApp } from "firebase/app";
import { getToken, initializeAppCheck, ReCaptchaEnterpriseProvider } from "firebase/app-check";

const EXTENSION_ORIGIN = "chrome-extension://jkemlohoabppeblpfaimplefhifngjjo";

const env = import.meta.env;
if (env.DEV) (globalThis as { FIREBASE_APPCHECK_DEBUG_TOKEN?: string | boolean }).FIREBASE_APPCHECK_DEBUG_TOKEN = env.VITE_APPCHECK_DEBUG_TOKEN || true;
const app = initializeApp(firebaseOptionsFromEnv(env, "VITE_")!);
const appCheck = initializeAppCheck(app, { provider: new ReCaptchaEnterpriseProvider(env.VITE_RECAPTCHA_SITE_KEY) });

addEventListener("message", async (e) => {
  if (e.origin !== EXTENSION_ORIGIN || e.source !== parent || e.data?.type !== "appcheck:get") return;
  const reply = (body: object) => parent.postMessage({ type: "appcheck:token", id: e.data.id, ...body }, EXTENSION_ORIGIN);
  try {
    const { token } = await getToken(appCheck);
    // The SDK doesn't expose the expiry; read it from the token (a JWT).
    const { exp } = JSON.parse(atob(token.split(".")[1]!.replace(/-/g, "+").replace(/_/g, "/"))) as { exp: number };
    reply({ token, expireTimeMillis: exp * 1000 });
  } catch (err) {
    reply({ error: String(err) });
  }
});
