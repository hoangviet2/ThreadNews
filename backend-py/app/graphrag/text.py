"""URL cleanup, hashing and similarity helpers (docs/GRAPHRAG.md §3.2)."""

import hashlib
import math
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TRACKING = re.compile(r"^(utm_|fbclid$|gclid$|mc_|ref$|ref_src$|cmpid$|ocid$)", re.I)


def canonical_url(raw: str) -> str:
    try:
        u = urlsplit(raw.strip())
        if not u.scheme or not u.hostname:
            return raw.strip()
        host = u.hostname.removeprefix("www.")
        if u.port and u.port != {"http": 80, "https": 443}.get(u.scheme):
            host = f"{host}:{u.port}"
        query = urlencode([(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True) if not _TRACKING.match(k)])
        return urlunsplit((u.scheme, host, u.path or "/", query, "")).removesuffix("/")
    except ValueError:
        return raw.strip()


def sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:32]


def url_hash(url: str) -> str:
    return sha(canonical_url(url))


def cosine(a, b) -> float:
    if a is None or b is None or len(a) != len(b):
        return 0.0
    dot = sum(float(x) * float(y) for x, y in zip(a, b))
    na = sum(float(x) ** 2 for x in a)
    nb = sum(float(y) ** 2 for y in b)
    return dot / math.sqrt(na * nb) if na and nb else 0.0


def jaccard(a, b) -> float:
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a or b else 0.0


def overlap(a, b) -> float:
    """|A∩B| / min(|A|,|B|): fair when one side (a story's accumulated entities) keeps growing."""
    a, b = set(a), set(b)
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def tokens(s: str) -> int:
    """~4 characters per token."""
    return math.ceil(len(s) / 4)
