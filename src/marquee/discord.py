"""Discord webhook: post the weekly message once, then keep editing it.

Discord API v10, see https://discord.com/developers/docs/resources/webhook
- The message is Components V2 (flag 1 << 15): a container with text, the image and link
  buttons, no `content`. `?with_components=true` is required, or a channel webhook drops them.
- Execute with `?wait=true` so the response carries the message id.
- Edit with PATCH `/messages/{id}`. Files sent on an edit are *appended* unless the
  `attachments` array lists exactly what should remain, so every edit sends the new image as
  `files[0]` and `attachments: [{"id": 0, ...}]`, which replaces the old one.
- `allowed_mentions: {"parse": []}` so a title can never ping anyone.
- 429 responses carry `retry_after` (seconds); we wait and retry.
- Error code 10008 (Unknown Message) means someone deleted the message: post a new one.
- Error code 10015 (Unknown Webhook) means the webhook is gone: stop and say so.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from itertools import count
from typing import Any

import httpx

from . import __version__

log = logging.getLogger("marquee.discord")

API = "https://discord.com/api/v10"
FLAG_SUPPRESS_NOTIFICATIONS = 1 << 12
FLAG_COMPONENTS_V2 = 1 << 15
UNKNOWN_MESSAGE = 10008
UNKNOWN_WEBHOOK = 10015


class WebhookError(RuntimeError):
    pass


class PostUncertain(WebhookError):
    """The request may already have created a message."""


class MessageGone(WebhookError):
    """The message we wanted to edit no longer exists."""


@dataclass
class Message:
    id: str
    channel_id: str | None = None


def _webhook_parts(url: str) -> tuple[str, str]:
    parts = url.rstrip("/").split("/")
    return parts[-2], parts[-1]


class Webhook:
    def __init__(
        self, url: str, username: str | None = None, avatar_url: str | None = None, timeout: float = 30.0
    ):
        webhook_id, token = _webhook_parts(url)
        self.webhook_id = webhook_id
        self._base = f"{API}/webhooks/{webhook_id}/{token}"
        self.username, self.avatar_url = username, avatar_url
        self._c = httpx.Client(timeout=timeout, headers={"User-Agent": f"marquee/{__version__}"})

    def close(self) -> None:
        self._c.close()

    def _send(self, method: str, url: str, **kw: Any) -> httpx.Response:
        for attempt in count(1):
            try:
                r = self._c.request(method, url, **kw)
            except httpx.RequestError as e:
                reason = f"Discord {method} failed ({type(e).__name__})"
                if method == "POST" and not isinstance(
                    e, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)
                ):
                    raise PostUncertain(reason) from None
                if attempt == 5:
                    raise WebhookError(reason) from None
                time.sleep(2 * attempt)
                continue
            if r.status_code == 429 and attempt < 5:
                try:
                    body = r.json()
                except ValueError:
                    body = {}
                retry = body.get("retry_after") if isinstance(body, dict) else None
                try:
                    wait = float(retry or r.headers.get("Retry-After") or 2)
                except (TypeError, ValueError):
                    return r
                if not 0 <= wait <= 60:
                    return r  # leave long waits for the next cycle
                log.warning("Discord rate limit, waiting %.1fs", wait)
                time.sleep(wait + 0.25)
                continue
            if method == "POST" and r.status_code >= 500:
                raise PostUncertain(f"Discord POST failed (HTTP {r.status_code})")
            if r.status_code >= 500 and attempt < 5:
                time.sleep(2 * attempt)
                continue
            return r

    @staticmethod
    def _error_code(r: httpx.Response) -> int | None:
        # Never pass response text through to logs. A proxy could echo the webhook URL.
        try:
            body = r.json()
        except ValueError:
            return None
        code = body.get("code") if isinstance(body, dict) else None
        return code if isinstance(code, int) else None

    def info(self) -> dict[str, Any]:
        """GET the webhook: proves the URL works without posting anything."""
        r = self._send("GET", self._base)
        if r.status_code != 200:
            code = self._error_code(r)
            raise WebhookError(f"webhook check failed: HTTP {r.status_code} (code {code})")
        data = r.json()
        return {
            "name": data.get("name"),
            "channel_id": data.get("channel_id"),
            "guild_id": data.get("guild_id"),
        }

    def _payload(
        self, components: list[dict[str, Any]], filename: str, silent: bool, *, edit: bool
    ) -> dict[str, Any]:
        flags = FLAG_COMPONENTS_V2
        payload: dict[str, Any] = {
            "components": components,
            "allowed_mentions": {"parse": []},
            "attachments": [{"id": 0, "filename": filename}],
        }
        if edit:
            # a message from before Components V2 still carries text; V2 needs it cleared
            payload.update(content=None, embeds=[])
        else:
            if self.username:
                payload["username"] = self.username
            if self.avatar_url:
                payload["avatar_url"] = self.avatar_url
            if silent:
                flags |= FLAG_SUPPRESS_NOTIFICATIONS
        payload["flags"] = flags
        return payload

    def _multipart(self, payload: dict[str, Any], png: bytes, filename: str) -> dict[str, Any]:
        return {
            "data": {"payload_json": json.dumps(payload, ensure_ascii=False)},
            "files": {"files[0]": (filename, png, "image/png")},
        }

    def post(
        self, components: list[dict[str, Any]], png: bytes, filename: str, silent: bool = True
    ) -> Message:
        r = self._send(
            "POST",
            self._base,
            params={"wait": "true", "with_components": "true"},
            **self._multipart(self._payload(components, filename, silent, edit=False), png, filename),
        )
        if not r.is_success:
            code = self._error_code(r)
            if code == UNKNOWN_WEBHOOK:
                raise WebhookError(
                    "the Discord webhook no longer exists; create a new one and update DISCORD_WEBHOOK_URL"
                )
            raise WebhookError(f"posting failed: HTTP {r.status_code} (code {code})")
        try:
            data = r.json()
        except ValueError:
            data = None
        if not isinstance(data, dict) or not str(data.get("id")).isdecimal():
            raise PostUncertain("Discord POST returned no valid message id")
        return Message(str(data["id"]), str(data.get("channel_id")))

    def edit(self, message_id: str, components: list[dict[str, Any]], png: bytes, filename: str) -> Message:
        r = self._send(
            "PATCH",
            f"{self._base}/messages/{message_id}",
            params={"with_components": "true"},
            **self._multipart(self._payload(components, filename, False, edit=True), png, filename),
        )
        if r.status_code == 200:
            data = r.json()
            return Message(str(data["id"]), str(data.get("channel_id")))
        code = self._error_code(r)
        if code == UNKNOWN_MESSAGE:
            raise MessageGone(message_id)
        if code == UNKNOWN_WEBHOOK:
            raise WebhookError(
                "the Discord webhook no longer exists; create a new one and update DISCORD_WEBHOOK_URL"
            )
        raise WebhookError(f"editing failed: HTTP {r.status_code} (code {code})")

    def delete(self, message_id: str) -> None:
        self._send("DELETE", f"{self._base}/messages/{message_id}")
