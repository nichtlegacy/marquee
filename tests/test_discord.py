import json

import httpx
import pytest
import respx

from marquee.discord import MessageGone, PostUncertain, Webhook, WebhookError

URL = "https://discord.com/api/webhooks/123/tok"
BASE = "https://discord.com/api/v10/webhooks/123/tok"
COMPONENTS = [{"type": 10, "content": "hi @everyone"}]


def payload_of(request: httpx.Request) -> dict:
    body = request.content.decode("latin-1")
    start = body.index("{", body.index('name="payload_json"'))
    return json.JSONDecoder().raw_decode(body[start:])[0]


@respx.mock
def test_post_sends_image_silently_without_mentions():
    route = respx.post(BASE).mock(return_value=httpx.Response(200, json={"id": "42", "channel_id": "7"}))
    hook = Webhook(URL, username="marquee")
    msg = hook.post(COMPONENTS, b"\x89PNG", "w.png", silent=True)
    assert msg.id == "42"
    req = route.calls.last.request
    assert req.url.params["wait"] == "true"
    assert req.url.params["with_components"] == "true"  # a channel webhook drops them otherwise
    p = payload_of(req)
    assert p["allowed_mentions"] == {"parse": []}
    assert p["flags"] == 4096 | 32768  # silent + Components V2
    assert p["components"] == COMPONENTS and "content" not in p
    assert p["attachments"] == [{"id": 0, "filename": "w.png"}]
    assert b'name="files[0]"; filename="w.png"' in req.content


@respx.mock
def test_edit_replaces_the_attachment():
    route = respx.patch(f"{BASE}/messages/42").mock(return_value=httpx.Response(200, json={"id": "42"}))
    Webhook(URL).edit("42", COMPONENTS, b"png", "w.png")
    req = route.calls.last.request
    assert req.url.params["with_components"] == "true"
    p = payload_of(req)
    assert p["attachments"] == [{"id": 0, "filename": "w.png"}]  # only the new file stays
    assert p["flags"] == 32768 and "username" not in p
    assert p["content"] is None and p["embeds"] == []  # turns a pre-V2 text message into V2


@respx.mock
def test_deleted_message_raises_message_gone():
    respx.patch(f"{BASE}/messages/42").mock(
        return_value=httpx.Response(404, json={"code": 10008, "message": "Unknown Message"})
    )
    with pytest.raises(MessageGone):
        Webhook(URL).edit("42", COMPONENTS, b"png", "w.png")


@respx.mock
def test_deleted_webhook_is_fatal():
    respx.patch(f"{BASE}/messages/42").mock(
        return_value=httpx.Response(404, json={"code": 10015, "message": "Unknown Webhook"})
    )
    with pytest.raises(WebhookError, match="no longer exists") as e:
        Webhook(URL).edit("42", COMPONENTS, b"png", "w.png")
    assert not isinstance(e.value, MessageGone)


@respx.mock
def test_rate_limit_is_respected(monkeypatch):
    slept: list[float] = []
    monkeypatch.setattr("marquee.discord.time.sleep", slept.append)
    respx.post(BASE).mock(
        side_effect=[
            httpx.Response(429, json={"retry_after": 1.5, "global": False}),
            httpx.Response(200, json={"id": "1"}),
        ]
    )
    assert Webhook(URL).post(COMPONENTS, b"png", "w.png").id == "1"
    assert slept and slept[0] >= 1.5


@respx.mock
def test_info_does_not_post():
    route = respx.get(BASE).mock(return_value=httpx.Response(200, json={"name": "News", "channel_id": "9"}))
    assert Webhook(URL).info()["name"] == "News"
    assert route.called


@pytest.mark.parametrize("response", [httpx.Response(502), httpx.ReadTimeout(BASE), httpx.Response(204)])
@respx.mock
def test_ambiguous_post_is_not_replayed(response):
    route = respx.post(BASE).mock(side_effect=[response])
    with pytest.raises(PostUncertain) as exc:
        Webhook(URL).post(COMPONENTS, b"png", "w.png")
    assert route.call_count == 1
    assert BASE not in str(exc.value)


@respx.mock
def test_edit_recovers_from_transport_and_server_errors(monkeypatch):
    monkeypatch.setattr("marquee.discord.time.sleep", lambda _: None)
    route = respx.patch(f"{BASE}/messages/42").mock(
        side_effect=[httpx.ReadTimeout(BASE), httpx.Response(502), httpx.Response(200, json={"id": "42"})]
    )
    assert Webhook(URL).edit("42", COMPONENTS, b"png", "w.png").id == "42"
    assert route.call_count == 3


@respx.mock
def test_ambiguous_404_never_triggers_repost_or_echoes_body():
    respx.patch(f"{BASE}/messages/42").respond(404, text=BASE)
    with pytest.raises(WebhookError) as exc:
        Webhook(URL).edit("42", COMPONENTS, b"png", "w.png")
    assert not isinstance(exc.value, MessageGone)
    assert BASE not in str(exc.value)


@respx.mock
def test_post_retries_only_when_connection_was_never_established(monkeypatch):
    monkeypatch.setattr("marquee.discord.time.sleep", lambda _: None)
    route = respx.post(BASE).mock(
        side_effect=[httpx.ConnectTimeout(BASE), httpx.Response(200, json={"id": "42"})]
    )
    assert Webhook(URL).post(COMPONENTS, b"png", "w.png").id == "42"
    assert route.call_count == 2
