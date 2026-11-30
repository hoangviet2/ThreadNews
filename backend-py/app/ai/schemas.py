"""Pydantic ports of the Zod schemas (frontend/shared/src/schemas, backend/graphRAG/src/schemas.ts).

Request models reject what is too long. Model-output models truncate instead, which also keeps length
limits out of the JSON schema sent to Gemini (it rejects schemas with many of them).
"""

from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints


def Cut(n: int):  # noqa: N802 - reads as a type
    return Annotated[str, BeforeValidator(lambda v: v[:n] if isinstance(v, str) else v)]


def Most(item, n: int):  # noqa: N802
    return Annotated[list[item], BeforeValidator(lambda v: v[:n] if isinstance(v, list) else v)]


Required = Annotated[str, StringConstraints(min_length=1, max_length=200)]
Status = Literal["current", "moved_on", "disputed"]
ChangeReason = Literal["revised", "contradicted", "overtaken"]


# ---------- requests ----------


class Claim(BaseModel):
    subject: Required
    predicate: Required
    value: Required
    asOf: str | None = None


EntityName = Annotated[str, StringConstraints(max_length=120)]


class RetrieveRequest(BaseModel):
    mode: Literal["local", "global"]
    headline: str = Field(max_length=300)
    claims: list[Claim] = Field(max_length=30)
    entities: list[EntityName] = Field(max_length=20)
    question: str | None = Field(max_length=500)
    storyId: str | None
    budget: Literal["device", "cloud"]
    # Sent by the check flow: a fresh match adds the article to the story's timeline (on-device graph checks never ingest).
    articleUrl: str | None = Field(default=None, max_length=2048)
    publisher: str | None = Field(default=None, max_length=200)
    publishedAt: str | None = None


class SearchRequest(BaseModel):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]


class CheckRequest(BaseModel):
    articleUrl: str = Field(max_length=2048)
    headline: str = Field(max_length=300)
    publisher: str | None = Field(default=None, max_length=200)
    publishedAt: str | None = None
    claims: list[Claim] = Field(max_length=30)
    entities: list[EntityName] = Field(max_length=20)
    storyId: str | None = None


class SeedRequest(BaseModel):
    item: CheckRequest


class ExplainerRequest(BaseModel):
    storyId: str = Field(min_length=1, max_length=128)


class AskRequest(BaseModel):
    storyId: str
    question: str = Field(min_length=1, max_length=500)
    mode: Literal["auto", "local", "global"]


class FollowRequest(BaseModel):
    storyId: str = Field(min_length=1, max_length=128)
    articleUrl: str = Field(max_length=2048)


# ---------- model output ----------


class Change(BaseModel):
    fact: str
    oldValue: str
    newValue: str
    reason: ChangeReason
    sourceUrl: str | None = None
    date: str | None = None
    citeIds: list[str] | None = None


class CheckResult(BaseModel):
    status: Status
    summary: Cut(300)
    changes: Most(Change, 5)


class StoryOut(BaseModel):
    title: Cut(200)
    summary: Cut(400)


class EventOut(BaseModel):
    tempId: Cut(20)
    date: Cut(30)
    headline: Cut(300)
    description: Cut(400)
    sourceUrls: Most(Cut(2048), 10)


class Replaces(BaseModel):
    value: Cut(200)
    reason: ChangeReason


class ClaimOut(BaseModel):
    tempId: Cut(20)
    eventTempId: Cut(20)
    subject: Cut(200)
    predicate: Cut(200)
    value: Cut(200)
    asOf: Cut(30) | None = None
    sourceUrls: Most(Cut(2048), 10)
    disputedBy: Most(Cut(2048), 10) | None = None
    replaces: Replaces | None = None


class EntityOut(BaseModel):
    tempId: Cut(20)
    name: Cut(120)
    type: Literal["person", "org", "place", "thing"]
    description: Cut(300)
    aliases: Most(Cut(120), 5)


class Mention(BaseModel):
    claimTempId: Cut(20) | None = None
    eventTempId: Cut(20) | None = None
    entityTempId: Cut(20)


class Relation(BaseModel):
    a: Cut(20)
    b: Cut(20)
    relation: Cut(80)


class SourceOut(BaseModel):
    url: Cut(2048)
    publisher: Cut(200)
    title: Cut(300)
    publishedAt: Cut(30) | None = None


class GraphExtraction(BaseModel):
    story: StoryOut
    events: Most(EventOut, 10)
    claims: Most(ClaimOut, 30)
    entities: Most(EntityOut, 20)
    mentions: Most(Mention, 100)
    relations: Most(Relation, 40)
    sources: Most(SourceOut, 15)


class CheckAndExtract(BaseModel):
    check: CheckResult
    extraction: GraphExtraction


class WhatChanged(BaseModel):
    id: Literal["what_changed"]
    title: str
    body: str
    citations: list[int]


class Background(BaseModel):
    id: Literal["background"]
    title: str
    body: str
    citations: list[int]


class BiggerPicture(BaseModel):
    id: Literal["bigger_picture"]
    title: str
    body: str
    citations: list[int]
    topic: str | None = None


class DisputedItem(BaseModel):
    text: str
    state: Literal["known", "disputed"]


class KnownDisputed(BaseModel):
    id: Literal["known_disputed"]
    title: str
    items: list[DisputedItem]


class Term(BaseModel):
    term: str
    definition: str


class Glossary(BaseModel):
    id: Literal["glossary"]
    title: str
    items: list[Term]


class ExplainerOutput(BaseModel):
    sections: Most(WhatChanged | Background | BiggerPicture | KnownDisputed | Glossary, 5)


class MapAnswer(BaseModel):
    answer: Cut(600)


class AskAnswer(BaseModel):
    answer: Cut(1200)
    citations: Most(str, 12)
    confident: bool


class CommunitySummary(BaseModel):
    title: Cut(80)
    summary: Cut(1000)
