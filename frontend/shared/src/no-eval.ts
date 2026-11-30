/**
 * Side-effect module for extension pages, which forbid eval (MV3 CSP, CLAUDE.md hard rule 8).
 * Zod v4 probes `new Function("")` whenever an object schema is *defined* unless `jitless` is set, and
 * our schemas are defined at module load, so this must be the page's first import (it imports only zod).
 */
import { z } from "zod";

z.config({ jitless: true });
