"""One shared, throttled client for all CMS Marketplace API calls.

Implements the design.md "Handling the API rate limit" layer:
  - token bucket, sized from the X-RateLimit-Limit-second response header
  - exponential backoff + jitter on 429 (honoring RateLimit-Reset / Retry-After)
  - request merging: identical in-flight GETs share one network call
  - 24h cache of public answers (typeahead, coverage) keyed by path+params

The API key is read once via app.cms.secrets and sent as the `apikey` query
param on every call. Everything is async (FastAPI endpoints await it).
"""

import asyncio
import json
import random

import httpx

from app.cms.secrets import get_cms_api_key

BASE_URL = "https://marketplace.api.healthcare.gov/api/v1"
CACHE_TTL_SECONDS = 24 * 60 * 60
MAX_RETRIES = 4
# Safe starting rate until we see the server's advertised per-second limit.
INITIAL_RATE_PER_SEC = 40.0
# Stay comfortably under the advertised limit (200/sec observed).
RATE_SAFETY_FACTOR = 0.8


class _TokenBucket:
    def __init__(self, rate: float, capacity: float) -> None:
        self._rate = rate
        self._capacity = capacity
        self._tokens = capacity
        self._loop = asyncio.get_event_loop()
        self._updated = self._loop.time()
        self._lock = asyncio.Lock()

    def set_rate(self, rate: float) -> None:
        self._rate = rate
        self._capacity = max(self._capacity, rate)

    async def acquire(self) -> None:
        async with self._lock:
            while True:
                now = self._loop.time()
                self._tokens = min(self._capacity, self._tokens + (now - self._updated) * self._rate)
                self._updated = now
                if self._tokens >= 1:
                    self._tokens -= 1
                    return
                await asyncio.sleep((1 - self._tokens) / self._rate)


class CMSClient:
    def __init__(self) -> None:
        self._http = httpx.AsyncClient(base_url=BASE_URL, timeout=15.0)
        self._bucket = _TokenBucket(INITIAL_RATE_PER_SEC, INITIAL_RATE_PER_SEC)
        self._cache: dict[str, tuple[float, object]] = {}
        self._inflight: dict[str, asyncio.Future] = {}
        self._loop = asyncio.get_event_loop()

    async def aclose(self) -> None:
        await self._http.aclose()

    @staticmethod
    def _cache_key(path: str, params: dict) -> str:
        items = sorted((k, str(v)) for k, v in params.items())
        return path + "?" + "&".join(f"{k}={v}" for k, v in items)

    def _adapt_rate(self, resp: httpx.Response) -> None:
        limit = resp.headers.get("X-RateLimit-Limit-second")
        if limit:
            try:
                self._bucket.set_rate(max(1.0, float(limit) * RATE_SAFETY_FACTOR))
            except ValueError:
                pass

    async def get(self, path: str, params: dict | None = None) -> object:
        """GET a CMS endpoint (path relative to BASE_URL). Cached 24h, merged,
        throttled, retried on 429. Returns parsed JSON."""
        params = dict(params or {})
        key = self._cache_key(path, params)

        cached = self._cache.get(key)
        if cached and cached[0] > self._loop.time():
            return cached[1]

        # Request merging: if an identical GET is already in flight, await it.
        existing = self._inflight.get(key)
        if existing is not None:
            return await existing

        future: asyncio.Future = self._loop.create_future()
        self._inflight[key] = future
        try:
            result = await self._fetch(path, params)
            self._cache[key] = (self._loop.time() + CACHE_TTL_SECONDS, result)
            future.set_result(result)
            return result
        except Exception as exc:  # propagate to all mergers, then re-raise
            future.set_exception(exc)
            raise
        finally:
            self._inflight.pop(key, None)

    async def _fetch(self, path: str, params: dict) -> object:
        call_params = {**params, "apikey": get_cms_api_key()}
        for attempt in range(MAX_RETRIES):
            await self._bucket.acquire()
            resp = await self._http.get(path, params=call_params)
            self._adapt_rate(resp)

            if resp.status_code == 429:
                retry_after = resp.headers.get("Retry-After") or resp.headers.get("RateLimit-Reset")
                base = float(retry_after) if (retry_after and retry_after.isdigit()) else 2 ** attempt
                await asyncio.sleep(base + random.random())
                continue

            resp.raise_for_status()
            return resp.json()

        raise httpx.HTTPError(f"CMS API still rate-limited after {MAX_RETRIES} retries: {path}")

    async def post(self, path: str, body: dict) -> object:
        """POST a CMS endpoint with a JSON body. Same throttle/retry/24h-cache
        as get(); cache key is the path + the JSON body (public query, no PII —
        bodies carry only ZIP/county, ages and public NPIs/RxCUIs)."""
        key = path + "?" + json.dumps(body, sort_keys=True)
        cached = self._cache.get(key)
        if cached and cached[0] > self._loop.time():
            return cached[1]
        existing = self._inflight.get(key)
        if existing is not None:
            return await existing

        future: asyncio.Future = self._loop.create_future()
        self._inflight[key] = future
        try:
            result = await self._post_fetch(path, body)
            self._cache[key] = (self._loop.time() + CACHE_TTL_SECONDS, result)
            future.set_result(result)
            return result
        except Exception as exc:
            future.set_exception(exc)
            raise
        finally:
            self._inflight.pop(key, None)

    async def _post_fetch(self, path: str, body: dict) -> object:
        for attempt in range(MAX_RETRIES):
            await self._bucket.acquire()
            resp = await self._http.post(path, params={"apikey": get_cms_api_key()}, json=body)
            self._adapt_rate(resp)

            if resp.status_code == 429:
                retry_after = resp.headers.get("Retry-After") or resp.headers.get("RateLimit-Reset")
                base = float(retry_after) if (retry_after and retry_after.isdigit()) else 2 ** attempt
                await asyncio.sleep(base + random.random())
                continue

            resp.raise_for_status()
            return resp.json()

        raise httpx.HTTPError(f"CMS API still rate-limited after {MAX_RETRIES} retries: {path}")


_client: CMSClient | None = None


def get_cms_client() -> CMSClient:
    global _client
    if _client is None:
        _client = CMSClient()
    return _client
