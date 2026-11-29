"""Gemini via google-genai: Developer API with a key, or Vertex AI (GEMINI_VERTEX). Every failure surfaces as upstream_error (502)."""

import asyncio
import json
import logging
import math

import httpx
from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError

from app import config
from app.errors import ApiError

_client: genai.Client | None = None


def client() -> genai.Client:
    global _client
    if not _client:
        auth = (
            {"vertexai": True, "project": config.PROJECT_ID, "location": "global"} if config.GEMINI_VERTEX else {"api_key": config.secret("GEMINI_API_KEY")}
        )
        _client = genai.Client(**auth, http_options=types.HttpOptions(timeout=20_000))
    return _client


def _meter(model: str, usage, searches: int = 0) -> None:
    """Every call's token use goes to the log (cost visibility)."""
    logging.info(
        json.dumps(
            {
                "msg": "gemini usage",
                "model": model,
                "input": getattr(usage, "prompt_token_count", 0) or 0,
                "output": getattr(usage, "candidates_token_count", 0) or 0,
                "thoughts": getattr(usage, "thoughts_token_count", 0) or 0,
                "searches": searches,
            }
        )
    )


async def _generate(model: str, prompt: str, **cfg):
    return await client().aio.models.generate_content(
        model=model, contents=prompt, config=types.GenerateContentConfig(thinking_config=types.ThinkingConfig(thinking_level="LOW"), **cfg)
    )


async def _resolve(http: httpx.AsyncClient, uri: str) -> str:
    """Grounding chunks are redirect links that differ per call; follow one hop to the article URL."""
    try:
        r = await http.head(uri)
        return r.headers.get("location", uri)
    except httpx.HTTPError:
        return uri


async def grounded(model: str, prompt: str, temperature: float = 0.2) -> dict:
    """Free text + Google Search metadata: {text, grounding, found}."""
    try:
        # Search plus long answers overrun the default timeout.
        r = await _generate(
            model,
            prompt,
            tools=[types.Tool(google_search=types.GoogleSearch())],
            temperature=temperature,
            max_output_tokens=4096,
            http_options=types.HttpOptions(timeout=45_000),
        )
        gm = r.candidates[0].grounding_metadata if r.candidates else None
        _meter(model, r.usage_metadata, len((gm and gm.web_search_queries) or []))
        web = [c.web for c in ((gm and gm.grounding_chunks) or []) if c.web and c.web.uri]
        async with httpx.AsyncClient(timeout=3, follow_redirects=False) as http:
            urls = await asyncio.gather(*[_resolve(http, w.uri) for w in web])
        found = [{"url": u, "title": w.title or getattr(w, "domain", None) or ""} for u, w in zip(urls, web)]
        grounding = None
        if gm:
            html = gm.search_entry_point.rendered_content if gm.search_entry_point else None
            grounding = {
                **({"searchEntryPointHtml": html} if html else {}),
                "chunks": [{"uri": f["url"], "title": f["title"]} for f in found],
                "supports": [
                    {"start": (s.segment and s.segment.start_index) or 0, "end": (s.segment and s.segment.end_index) or 0, "chunkIndices": s.grounding_chunk_indices or []}
                    for s in (gm.grounding_supports or [])
                ],
            }
        return {"text": r.text or "", "grounding": grounding, "found": found}
    except ApiError:
        raise
    except Exception as e:
        logging.error("gemini failed: %s", e)
        raise ApiError("upstream_error") from None


def shape_only(schema):
    """Drop titles and defaults: Gemini only needs the shape. Property names are left alone."""
    if isinstance(schema, list):
        return [shape_only(s) for s in schema]
    if not isinstance(schema, dict):
        return schema
    return {
        k: ({name: shape_only(sub) for name, sub in v.items()} if k in ("properties", "$defs") else shape_only(v))
        for k, v in schema.items()
        if k not in ("title", "default")
    }


async def json_out[T: BaseModel](schema: type[T], model: str, prompt: str, temperature: float = 0.1) -> T:
    """Structured output: JSON schema from the model, validated with it, one retry."""
    json_schema = shape_only(schema.model_json_schema())
    try:
        for _ in range(2):
            r = await _generate(model, prompt, temperature=temperature, response_mime_type="application/json", response_json_schema=json_schema)
            _meter(model, r.usage_metadata)
            try:
                return schema.model_validate_json(r.text or "")
            except ValidationError as e:
                logging.warning("unexpected model output: %s", e.errors(include_input=False)[:3])
    except Exception as e:
        logging.error("gemini failed: %s", e)
        raise ApiError("upstream_error") from None
    raise ApiError("upstream_error", message="The AI returned an unexpected format.")


async def embed(texts: list[str]) -> list[list[float]]:
    cfg = await config.rc()
    out: list[list[float]] = []
    try:
        for i in range(0, len(texts), 100):
            # One Content per text: gemini-embedding-2 merges a plain list of strings into a single vector.
            contents = [types.Content(role="user", parts=[types.Part(text=t)]) for t in texts[i : i + 100]]
            r = await client().aio.models.embed_content(
                model=cfg["model_embedding"], contents=contents, config=types.EmbedContentConfig(output_dimensionality=cfg["embedding_dims"])
            )
            for e in r.embeddings or []:
                n = math.hypot(*e.values) or 1.0
                out.append([x / n for x in e.values])
    except Exception as e:
        logging.error("gemini embed failed: %s", e)
        raise ApiError("upstream_error") from None
    if len(out) != len(texts):
        logging.error("embedding count mismatch: want %s got %s", len(texts), len(out))
        raise ApiError("upstream_error")
    return out
