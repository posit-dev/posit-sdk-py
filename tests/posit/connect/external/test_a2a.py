from __future__ import annotations

import asyncio
import base64
import json
import logging
import subprocess
import sys
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from a2a.types import AgentSkill
from a2a.utils.errors import UnsupportedOperationError
from fastapi.testclient import TestClient
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from typing_extensions import TYPE_CHECKING, Any, cast

from posit.connect.external import a2a
from posit.connect.external._a2a_request import A2ARequest, visitor_guid_from_token

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Sequence

ROOT = Path(__file__).resolve().parents[4]
CARD_PATH = "/.well-known/agent-card.json"
JSONRPC_PATH = "/a2a/jsonrpc"
TOKEN_HEADER = "Posit-Connect-User-Session-Token"
BASE_URL_HEADER = "RStudio-Connect-App-Base-URL"
FAILURE_TEXT = "The agent could not answer this request. Try again later."
TOKEN_REQUIRED_TEXT = "A Posit-Connect-User-Session-Token header that names a visitor is required."
ALLOWED_HEADERS = {
    "posit-connect-user-session-token",
    "rstudio-connect-credentials",
    "rstudio-connect-app-base-url",
    "a2a-version",
    "user-agent",
    "accept-language",
}
SKILL = AgentSkill(id="lookup", name="Lookup", description="Looks things up.", tags=["data"])
LOGGER_NAME = "posit.connect.external.a2a"
TRUSTED_BODY = "This answer comes from a trusted calculation."
UNTRUSTED_BODY = (
    "This answer was not produced by a trusted calculation and does not cite trusted context."
)
BADGE_INFO = '<commons-provenance-info class="commons-provenance-info"></commons-provenance-info>'
# The badges that the server builds from its own table. Neither has an icon attribute.
TRUSTED_BADGE = f'<shiny-aside label="Trusted">{TRUSTED_BODY} {BADGE_INFO}</shiny-aside>'
UNTRUSTED_BADGE = f'<shiny-aside label="Untrusted">{UNTRUSTED_BODY} {BADGE_INFO}</shiny-aside>'
# A verified citation as Commons writes it. Text in this shape must not make an answer Cited.
CITATION = (
    '<shiny-aside label="documentation">'
    '<span class="commons-citation-title"><span class="commons-citation-title-label">'
    "documentation</span></span>\n\n> Revenue is the sum of booked order amounts.</shiny-aside>"
)


def _badge_part(html: str) -> dict[str, Any]:
    return {
        "text": html,
        "mediaType": "text/html",
        "metadata": {"commons": {"kind": "provenance-badge"}},
    }


def _tool_turn(*tags: Any) -> SimpleNamespace:
    """Return a turn whose tool results carry the given tags, as Commons records them.

    The turn also holds a text content without an ``extra`` attribute, and one with ``extra=None``.
    """
    results = [SimpleNamespace(extra={"commons_tag": tag}) for tag in tags]
    text = SimpleNamespace(text="Answer.")
    return SimpleNamespace(contents=[text, SimpleNamespace(extra=None), *results])


def _turn(*contents: Any) -> SimpleNamespace:
    """Return a turn that holds the given contents."""
    return SimpleNamespace(contents=list(contents))


_UNSET: Any = object()
# The text that Commons appends to the first `search_context` result of a turn. It is an
# instruction to the model, not a retrieved document.
REMINDER = "Cite the context you used as a blockquote after your answer."


def _result(
    value: Any,
    tool: str = "search_context",
    error: Exception | None = None,
    extra: Any = _UNSET,
) -> SimpleNamespace:
    """Return a tool result as the turn history holds it, with the name of the tool that made it.

    A ``search_context`` result carries its text under ``commons_context_text``, as the
    application's tool writes it. Pass ``extra`` to set another mapping.
    """
    if extra is _UNSET:
        extra = {"commons_context_text": value} if tool == "search_context" else None
    return SimpleNamespace(
        value=value, error=error, extra=extra, request=SimpleNamespace(name=tool)
    )


def _retrieval(text: str) -> SimpleNamespace:
    """Return a ``search_context`` result as Commons builds it: its value ends with the reminder."""
    return _result(f"{text}\n\n{REMINDER}", extra={"commons_context_text": text})


def _exchange(*tags: Any) -> list[SimpleNamespace]:
    """Return the turns that one message adds, where its tool results carry the given tags."""
    return [_tool_turn(*tags)]


def _citation(quote: str, reason: str = "The definition is in the docs.") -> str:
    """Return a citation aside in the shape that Commons renders for a prose source."""
    return (
        '<shiny-aside label="documentation" icon="/commons/figs/citation-mark.svg">'
        '<span class="commons-citation-title"><img src="/commons/figs/citation-prose.svg" alt="">'
        '<span class="commons-citation-title-label">documentation</span></span>\n\n'
        f"{reason}\n\n> {quote}</shiny-aside>"
    )


RETRIEVED_DOCS = (
    "Revenue is the sum of booked order amounts.\n\n---\n\nRefunds are excluded from revenue."
)
CITATION_SOURCE = "Retrieved Commons context"
CITED_BODY = "This answer cites context from a trusted source that supports its approach."
CITED_BADGE = f'<shiny-aside label="Cited">{CITED_BODY} {BADGE_INFO}</shiny-aside>'


@pytest.fixture(autouse=True)
def _no_connect_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CONNECT_SERVER", raising=False)
    monkeypatch.delenv("CONNECT_CONTENT_GUID", raising=False)


def _jwt_with_payload(payload: bytes) -> str:
    def encode(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

    return f"{encode(b'{}')}.{encode(payload)}.signature"


def _token(sub: str, exp: int = 1) -> str:
    return _jwt_with_payload(json.dumps({"sub": sub, "exp": exp}).encode())


class RecordingAgent:
    """An agent that answers with fixed chunks and records each question.

    ``fail_at`` selects where the agent raises. ``"start"`` raises before it returns the stream,
    and ``"stream"`` raises after the first chunk. ``exchange_turns[n]`` holds the turns that
    message ``n`` adds to the turn history during the stream, as Commons does.
    """

    def __init__(
        self,
        chunks: tuple[Any, ...],
        fail_at: str | None,
        exchange_turns: Sequence[Sequence[Any]] = (),
    ) -> None:
        self.chunks = chunks
        self.fail_at = fail_at
        self.exchange_turns = exchange_turns
        self.questions: list[str] = []
        self._turns: list[Any] = []

    def get_turns(self) -> list[Any]:
        return list(self._turns)

    async def stream_async(self, text: str, *, content: str) -> AsyncIterator[Any]:
        index = len(self.questions)
        self.questions.append(text)
        if self.fail_at == "start":
            raise RuntimeError("boom: start")
        return self._stream(index)

    async def _stream(self, index: int) -> AsyncIterator[Any]:
        for chunk in self.chunks:
            yield chunk
        if self.fail_at == "stream":
            raise RuntimeError("boom: stream")
        if index < len(self.exchange_turns):
            self._turns.extend(self.exchange_turns[index])


class Factory:
    """Builds a `RecordingAgent` for each conversation and records the request that opened it.

    ``fail_at="factory"`` makes the factory itself raise.
    """

    def __init__(
        self,
        chunks: tuple[Any, ...] = ("Answer.",),
        fail_at: str | None = None,
        exchange_turns: Sequence[Sequence[Any]] = (),
    ) -> None:
        self.chunks = chunks
        self.fail_at = fail_at
        self.exchange_turns = exchange_turns
        self.requests: list[Any] = []
        self.agents: list[RecordingAgent] = []

    def __call__(self, request: Any) -> RecordingAgent:
        self.requests.append(request)
        if self.fail_at == "factory":
            raise RuntimeError("boom: factory")
        agent_fail_at = self.fail_at if self.fail_at in ("start", "stream") else None
        agent = RecordingAgent(self.chunks, agent_fail_at, self.exchange_turns)
        self.agents.append(agent)
        return agent


class SlowAgent:
    """An agent whose stream waits before it yields. It records start and end in ``events``."""

    def __init__(self, delay: float = 0.05, events: list[tuple[str, str]] | None = None) -> None:
        self.delay = delay
        self.events: list[tuple[str, str]] = [] if events is None else events

    def get_turns(self) -> list[Any]:
        return []

    async def stream_async(self, text: str, *, content: str) -> AsyncIterator[str]:
        async def stream() -> AsyncIterator[str]:
            self.events.append(("start", text))
            await asyncio.sleep(self.delay)
            self.events.append(("end", text))
            yield "done"

        return stream()


def _app(factory: Any, **kwargs: Any) -> Any:
    return a2a.create_app(
        factory,
        name="Test agent",
        description="Test agent.",
        skills=[SKILL],
        **kwargs,
    )


def _message(parts: list[str], context_id: str | None = None) -> dict[str, Any]:
    message: dict[str, Any] = {
        "messageId": "m1",
        "role": "ROLE_USER",
        "parts": [{"text": part} for part in parts],
    }
    if context_id is not None:
        message["contextId"] = context_id
    return message


def _body(text: str, context_id: str | None = None) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": "1",
        "method": "SendMessage",
        "params": {"message": _message([text], context_id)},
    }


def _headers(extra: dict[str, str] | None) -> dict[str, str]:
    return {"A2A-Version": "1.0", **(extra or {})}


def _with_visitor(headers: dict[str, str] | None) -> dict[str, str]:
    """Return the headers with a default session token, which a token in ``headers`` replaces."""
    return {TOKEN_HEADER: _token("visitor"), **(headers or {})}


def _send(
    client: Any,
    text: str,
    context_id: str | None = None,
    headers: dict[str, str] | None = None,
) -> Any:
    return client.post(
        JSONRPC_PATH, json=_body(text, context_id), headers=_headers(_with_visitor(headers))
    )


def _rpc(client: Any, method: str, params: dict[str, Any], token: str) -> dict[str, Any]:
    body = {"jsonrpc": "2.0", "id": "1", "method": method, "params": params}
    return client.post(JSONRPC_PATH, json=body, headers=_headers({TOKEN_HEADER: token})).json()


async def _async_send(
    client: Any,
    text: str,
    context_id: str,
    headers: dict[str, str] | None = None,
) -> Any:
    response = await client.post(
        JSONRPC_PATH,
        json=_body(text, context_id),
        headers=_headers(_with_visitor(headers)),
    )
    return response.json()


def _reply_context(response: Any) -> str:
    return response.json()["result"]["message"]["contextId"]


def _async_client(app: Any) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(transport=transport, base_url="http://testserver")


def _request(context_id: str, visitor: str = "alice") -> A2ARequest:
    return A2ARequest(
        context_id=context_id, user_session_token=_token(visitor), visitor_guid=visitor, headers={}
    )


def test_agent_card_describes_the_agent_and_its_api_key_scheme():
    with TestClient(_app(Factory())) as client:
        response = client.get(CARD_PATH)

    assert response.status_code == 200
    assert response.json() == {
        "name": "Test agent",
        "description": "Test agent.",
        "version": "0.1.0",
        "supportedInterfaces": [
            {
                "url": "http://testserver/a2a/jsonrpc",
                "protocolBinding": "JSONRPC",
                "protocolVersion": "1.0",
            }
        ],
        "provider": {"organization": "Posit Connect", "url": "http://testserver"},
        "capabilities": {"streaming": False},
        "securitySchemes": {
            "connectApiKey": {
                "apiKeySecurityScheme": {
                    "description": "Posit Connect API key, sent as `Key <api-key>`.",
                    "location": "header",
                    "name": "Authorization",
                }
            }
        },
        "securityRequirements": [{"schemes": {"connectApiKey": {}}}],
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["text/plain"],
        "skills": [
            {
                "id": "lookup",
                "name": "Lookup",
                "description": "Looks things up.",
                "tags": ["data"],
            }
        ],
    }


def test_one_app_serves_each_card_with_its_own_base_url():
    async def fetch_both() -> tuple[Any, Any]:
        async with _async_client(_app(Factory())) as client:
            return await asyncio.gather(
                client.get(
                    CARD_PATH, headers=[(BASE_URL_HEADER, "https://one.example/content/a")]
                ),
                client.get(
                    CARD_PATH, headers=[(BASE_URL_HEADER, "https://two.example/content/b")]
                ),
            )

    first, second = asyncio.run(fetch_both())

    assert first.json()["supportedInterfaces"][0]["url"] == (
        "https://one.example/content/a/a2a/jsonrpc"
    )
    assert second.json()["supportedInterfaces"][0]["url"] == (
        "https://two.example/content/b/a2a/jsonrpc"
    )


@pytest.mark.parametrize(
    ("headers", "env", "interface_base", "provider_url"),
    [
        pytest.param(
            [(BASE_URL_HEADER, "https://connect.example/content/abc/")],
            {"CONNECT_SERVER": "https://other.example/", "CONNECT_CONTENT_GUID": "guid-1"},
            "https://connect.example/content/abc",
            "https://other.example",
            id="forwarded-header-wins",
        ),
        pytest.param(
            [
                (BASE_URL_HEADER, "https://evil.example/content/x"),
                (BASE_URL_HEADER, "https://connect.example/content/real/"),
            ],
            {},
            "https://connect.example/content/real",
            "https://connect.example/content/real",
            id="last-forwarded-value-wins",
        ),
        pytest.param(
            [
                (BASE_URL_HEADER, "https://connect.example/content/real"),
                (BASE_URL_HEADER, "/"),
            ],
            {},
            "http://testserver",
            "http://testserver",
            id="invalid-last-value-falls-back-to-request",
        ),
        pytest.param(
            [(BASE_URL_HEADER, "javascript:alert(1)")],
            {},
            "http://testserver",
            "http://testserver",
            id="non-http-value-falls-back-to-request",
        ),
        pytest.param(
            [(BASE_URL_HEADER, "")],
            {"CONNECT_SERVER": "https://connect.example/", "CONNECT_CONTENT_GUID": "guid-1"},
            "https://connect.example/content/guid-1",
            "https://connect.example",
            id="empty-header-is-ignored",
        ),
        pytest.param(
            [],
            {"CONNECT_SERVER": "https://connect.example/", "CONNECT_CONTENT_GUID": "guid-1"},
            "https://connect.example/content/guid-1",
            "https://connect.example",
            id="server-and-guid-env",
        ),
        pytest.param(
            [],
            {"CONNECT_SERVER": "https://connect.example"},
            "http://testserver",
            "https://connect.example",
            id="server-without-guid-uses-request",
        ),
        pytest.param(
            [],
            {"CONNECT_CONTENT_GUID": "guid-1"},
            "http://testserver",
            "http://testserver",
            id="guid-without-server-uses-request",
        ),
        pytest.param([], {}, "http://testserver", "http://testserver", id="request-base-url"),
    ],
)
def test_agent_card_public_urls_follow_the_precedence(
    monkeypatch: pytest.MonkeyPatch,
    headers: list[tuple[str, str]],
    env: dict[str, str],
    interface_base: str,
    provider_url: str,
):
    for name, value in env.items():
        monkeypatch.setenv(name, value)

    with TestClient(_app(Factory())) as client:
        card = client.get(CARD_PATH, headers=headers).json()

    assert card["supportedInterfaces"][0]["url"] == f"{interface_base}/a2a/jsonrpc"
    assert card["provider"]["url"] == provider_url


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        pytest.param("plain text", "plain text", id="no-markup"),
        pytest.param(
            'Answer.<shiny-aside label="Trusted" icon="i.svg">'
            "<commons-provenance-info></commons-provenance-info></shiny-aside>",
            "Answer.",
            id="provenance-aside-removed",
        ),
        pytest.param(
            "Answer <b>bold</b> stays.",
            "Answer <b>bold</b> stays.",
            id="unknown-tags-kept",
        ),
        pytest.param(
            "Answer <span>highlighted</span>.",
            "Answer highlighted.",
            id="commons-tag-outside-aside-removed",
        ),
        pytest.param("x<br/>y", "x<br/>y", id="self-closing-tag-kept"),
        pytest.param("a<b and c>d", "a<b and c>d", id="no-space-comparison-kept"),
        pytest.param("a < b and c > d", "a < b and c > d", id="spaced-comparison-kept"),
        pytest.param(
            "List<int> and Map<String, int>",
            "List<int> and Map<String, int>",
            id="generics-kept",
        ),
        pytest.param(
            "Example:\n```\nVec<T>::new()\n```",
            "Example:\n```\nVec<T>::new()\n```",
            id="code-fence-kept",
        ),
        pytest.param(
            "Line one\n\n\n\nLine two\n \n \nLine three  \n",
            "Line one\n\nLine two\n\nLine three",
            id="blank-lines-collapsed",
        ),
        pytest.param(
            '<shiny-aside label="Trusted"></shiny-aside>\n  Answer',
            "Answer",
            id="leading-whitespace-stripped",
        ),
        pytest.param(
            'Fact.<shiny-aside label="Sales data"><p>quote</p></shiny-aside> More.'
            '<shiny-aside label="Cited"><span></span></shiny-aside>',
            "Fact. More.",
            id="asides-then-text",
        ),
        pytest.param(
            'Fact.<shiny-aside label="Sales data">quote</shiny-aside>',
            "Fact.",
            id="citation-aside-only",
        ),
        pytest.param(
            'Answer.<shiny-aside label="Cited">\nline one\nline two\n</shiny-aside>',
            "Answer.",
            id="aside-body-spans-lines",
        ),
        pytest.param(
            'Answer.<shiny-aside label="Trusted">partial body',
            "Answer.",
            id="unclosed-aside-runs-to-end",
        ),
        pytest.param(
            'Answer.<shiny-aside label="Trusted">first<shiny-aside label="Cited">second</shiny-aside>',
            "Answer.",
            id="unclosed-aside-ends-at-next-aside",
        ),
        pytest.param(
            "stray </shiny-aside> closer",
            "stray  closer",
            id="stray-closer-removed",
        ),
        pytest.param(
            "<shiny-aside label='Cited'>x</shiny-aside>",
            "",
            id="single-quoted-label",
        ),
        pytest.param(
            'Use label="Trusted" in text.',
            'Use label="Trusted" in text.',
            id="label-text-outside-aside-is-kept",
        ),
        pytest.param(
            '<shiny-aside data-label="Trusted">x</shiny-aside>',
            "",
            id="data-label-aside-removed",
        ),
        pytest.param(
            'Answer.<SHINY-ASIDE label="Trusted">x</SHINY-ASIDE>',
            "Answer.",
            id="upper-case-aside-removed",
        ),
        pytest.param(
            "Answer.<Shiny-Aside label='Cited'>x",
            "Answer.",
            id="mixed-case-unclosed-aside-removed",
        ),
    ],
)
def test_visible_text_strips_asides_and_commons_tags(raw: str, expected: str):
    assert a2a._visible_text(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param('<shiny-aside label="Trusted">' * 8000, id="closed-openers"),
        pytest.param('<shiny-aside label="Trusted"' * 8000, id="unterminated-tags"),
        pytest.param('<shiny-aside label="Trusted" icon="' * 8000, id="unterminated-icon-openers"),
    ],
)
def test_adversarial_unclosed_asides_are_cleaned_quickly(raw: str):
    started = time.perf_counter()
    result = a2a._visible_text(raw)
    elapsed = time.perf_counter() - started

    assert elapsed < 1.0
    assert result == ""


def test_message_returns_one_agent_message_with_provenance():
    chunks = (
        "Hello <b>there</b>.\n\n\n\n",
        (
            '<shiny-aside label="Trusted" icon="x.svg">'
            "<commons-provenance-info></commons-provenance-info></shiny-aside>"
        ),
    )
    with TestClient(_app(Factory(chunks=chunks, exchange_turns=(_exchange("A"),)))) as client:
        body = _send(client, "hi", "ctx-1").json()

    assert set(body) == {"jsonrpc", "id", "result"}
    assert body["jsonrpc"] == "2.0"
    assert body["id"] == "1"
    assert set(body["result"]) == {"message"}
    message = body["result"]["message"]
    assert uuid.UUID(message.pop("messageId")).version == 4
    assert message == {
        "contextId": "ctx-1",
        "role": "ROLE_AGENT",
        "parts": [{"text": "Hello <b>there</b>."}, _badge_part(TRUSTED_BADGE)],
        "metadata": {"commons": {"provenance": "Trusted"}},
    }


class _TagLikeA:
    """A non-string tag whose text reads as the trusted tag."""

    def __str__(self) -> str:
        return "A"


@pytest.mark.parametrize(
    ("tags", "label", "badge"),
    [
        pytest.param(("A",), "Trusted", TRUSTED_BADGE, id="data-tool-tag"),
        pytest.param(("B",), "Untrusted", UNTRUSTED_BADGE, id="citation-tag-without-citation"),
        pytest.param(("A", "B"), "Untrusted", UNTRUSTED_BADGE, id="citation-tag-beats-data"),
        pytest.param(("A", "A"), "Trusted", TRUSTED_BADGE, id="two-data-tags"),
        pytest.param((), "Untrusted", UNTRUSTED_BADGE, id="no-tool-ran"),
        pytest.param(("C",), "Untrusted", UNTRUSTED_BADGE, id="derived-tag-is-not-set-by-tools"),
        pytest.param(("Z",), "Untrusted", UNTRUSTED_BADGE, id="unknown-tag-is-ignored"),
        pytest.param((["A"], None, 1), "Untrusted", UNTRUSTED_BADGE, id="non-string-tags"),
        pytest.param((_TagLikeA(),), "Untrusted", UNTRUSTED_BADGE, id="tag-object-reads-as-a"),
    ],
)
def test_label_comes_from_the_tool_tags_of_the_turn(tags: tuple[Any, ...], label: str, badge: str):
    with TestClient(_app(Factory(exchange_turns=(_exchange(*tags),)))) as client:
        message = _send(client, "hi", "ctx-1").json()["result"]["message"]

    assert message["parts"] == [{"text": "Answer."}, _badge_part(badge)]
    assert message["metadata"] == {"commons": {"provenance": label}}


def test_tags_from_an_earlier_message_do_not_label_a_later_answer():
    factory = Factory(exchange_turns=(_exchange("A"), []))
    with TestClient(_app(factory)) as client:
        first = _send(client, "one", "ctx").json()["result"]["message"]
        second = _send(client, "two", "ctx").json()["result"]["message"]

    assert first["metadata"] == {"commons": {"provenance": "Trusted"}}
    assert second["metadata"] == {"commons": {"provenance": "Untrusted"}}
    assert second["parts"][1] == _badge_part(UNTRUSTED_BADGE)


class DelayedTurnsAgent:
    """Answers each message after a pause, and adds the turns that message's exchange holds."""

    def __init__(self, exchanges: Sequence[Sequence[Any]]) -> None:
        self.exchanges = exchanges
        self.messages = 0
        self._turns: list[Any] = []

    def get_turns(self) -> list[Any]:
        return list(self._turns)

    async def stream_async(self, text: str, *, content: str) -> AsyncIterator[str]:
        exchange = self.exchanges[self.messages]
        self.messages += 1

        async def stream() -> AsyncIterator[str]:
            await asyncio.sleep(0.05)
            self._turns.extend(exchange)
            yield "Answer."

        return stream()


def test_concurrent_messages_in_one_context_each_read_their_own_exchange():
    agent = DelayedTurnsAgent(([_tool_turn("A")], []))

    async def send_both() -> tuple[Any, Any]:
        async with _async_client(_app(lambda request: agent)) as client:
            return await asyncio.gather(
                _async_send(client, "one", "ctx"),
                _async_send(client, "two", "ctx"),
            )

    first, second = asyncio.run(send_both())

    assert first["result"]["message"]["metadata"] == {"commons": {"provenance": "Trusted"}}
    assert second["result"]["message"]["metadata"] == {"commons": {"provenance": "Untrusted"}}


@pytest.mark.parametrize(
    ("answer", "exchange", "label"),
    [
        pytest.param(
            "Fact." + _citation("Revenue is the sum of booked order amounts."),
            [_tool_turn("B"), _turn(_result(RETRIEVED_DOCS))],
            "Cited",
            id="quote-of-retrieved-document",
        ),
        pytest.param(
            "Fact." + _citation("Revenue is the sum of booked order amounts."),
            [_tool_turn("A", "B"), _turn(_result(RETRIEVED_DOCS))],
            "Cited",
            id="citation-tag-beats-data-tag",
        ),
        pytest.param(
            "Fact." + _citation("**Revenue** is the sum of booked order amounts."),
            [_tool_turn("B"), _turn(_result(RETRIEVED_DOCS))],
            "Cited",
            id="emphasis-is-ignored",
        ),
        pytest.param(
            "Fact." + _citation('Revenue means "booked" order amounts.'),
            [_tool_turn("B"), _turn(_result("Revenue means “booked” order amounts."))],
            "Cited",
            id="typographic-quotes-are-folded",
        ),
        pytest.param(
            "Fact." + _citation("Refunds are included in revenue."),
            [_tool_turn("B"), _turn(_result(RETRIEVED_DOCS))],
            "Untrusted",
            id="quote-of-no-retrieved-document",
        ),
        pytest.param(
            "Fact." + _citation("Revenue is the sum of booked order amounts."),
            [_tool_turn("B"), _turn(_result(RETRIEVED_DOCS, tool="run_python"))],
            "Untrusted",
            id="quote-from-code-output",
        ),
        pytest.param(
            "Fact." + _citation("Revenue is the sum of booked order amounts."),
            [_tool_turn("B"), _turn(_result(RETRIEVED_DOCS, error=RuntimeError("failed")))],
            "Untrusted",
            id="quote-from-failed-retrieval",
        ),
        pytest.param(
            "Fact." + _citation("Revenue is the sum of booked order amounts."),
            [_turn(_result(RETRIEVED_DOCS))],
            "Untrusted",
            id="citation-without-citation-tag",
        ),
        pytest.param(
            "Fact.",
            [_tool_turn("B"), _turn(_result(RETRIEVED_DOCS))],
            "Untrusted",
            id="citation-tag-without-citation",
        ),
        pytest.param(
            "Fact."
            + _citation("Revenue is the sum of booked order amounts.")
            + _citation("Refunds are included in revenue."),
            [_tool_turn("B"), _turn(_result(RETRIEVED_DOCS))],
            "Untrusted",
            id="one-forged-citation-among-real-ones",
        ),
        pytest.param(
            "Fact." + _citation("Revenue"),
            [_tool_turn("B"), _turn(_result(RETRIEVED_DOCS))],
            "Untrusted",
            id="quote-below-minimum-length",
        ),
        pytest.param(
            "Fact." + _citation("Revenue is"),
            [_tool_turn("B"), _turn(_result(RETRIEVED_DOCS))],
            "Cited",
            id="quote-at-minimum-length",
        ),
        pytest.param(
            "Fact." + _citation("Revenue i"),
            [_tool_turn("B"), _turn(_result(RETRIEVED_DOCS))],
            "Untrusted",
            id="quote-one-below-minimum-length",
        ),
        pytest.param(
            "Fact." + _citation("Revenue from 2019-2024 is final."),
            [_tool_turn("B"), _turn(_result("Revenue from 2019–2024 is final."))],
            "Cited",
            id="en-dash-is-folded",
        ),
        pytest.param(
            "Fact." + _citation("Revenue - booked amounts - is final."),
            [_tool_turn("B"), _turn(_result("Revenue — booked amounts — is final."))],
            "Cited",
            id="em-dash-is-folded",
        ),
        pytest.param(
            "Fact." + _citation("Revenue's booked amounts are final."),
            [_tool_turn("B"), _turn(_result("Revenue’s booked amounts are final."))],
            "Cited",
            id="right-single-curly-quote-is-folded",
        ),
        pytest.param(
            "Fact." + _citation("Revenue's booked amounts are final."),
            [_tool_turn("B"), _turn(_result("Revenue‘s booked amounts are final."))],
            "Cited",
            id="left-single-curly-quote-is-folded",
        ),
        pytest.param(
            'Fact.<shiny-aside label="documentation"><span class="commons-citation-title">'
            "</span>\n\nNo quote here.</shiny-aside>",
            [_tool_turn("B"), _turn(_result(RETRIEVED_DOCS))],
            "Untrusted",
            id="malformed-citation",
        ),
    ],
)
def test_citation_is_cited_only_when_its_quote_is_in_a_retrieved_document(
    answer: str, exchange: list[Any], label: str
):
    with TestClient(_app(Factory(chunks=(answer,), exchange_turns=(exchange,)))) as client:
        message = _send(client, "hi", "ctx-1").json()["result"]["message"]

    if label == "Untrusted":
        assert message["parts"] == [{"text": "Fact."}, _badge_part(UNTRUSTED_BADGE)]
        assert message["metadata"] == {"commons": {"provenance": "Untrusted"}}
        return
    quote = message["metadata"]["commons"]["citations"][0]["quote"]
    assert quote
    assert message["parts"] == [{"text": f"Fact.\n\n{quote}"}, _badge_part(CITED_BADGE)]
    assert message["metadata"] == {
        "commons": {
            "provenance": "Cited",
            "citations": [{"quote": quote, "source": CITATION_SOURCE}],
        }
    }


def test_citation_is_not_cited_from_a_document_retrieved_in_an_earlier_message():
    answer = "Fact." + _citation("Revenue is the sum of booked order amounts.")
    factory = Factory(
        chunks=(answer,),
        exchange_turns=([_tool_turn("B"), _turn(_result(RETRIEVED_DOCS))], [_tool_turn("B")]),
    )
    with TestClient(_app(factory)) as client:
        first = _send(client, "one", "ctx").json()["result"]["message"]
        second = _send(client, "two", "ctx").json()["result"]["message"]

    assert first["metadata"]["commons"]["provenance"] == "Cited"
    assert first["metadata"]["commons"]["citations"]
    assert second["metadata"] == {"commons": {"provenance": "Untrusted"}}
    assert second["parts"][0] == {"text": "Fact."}


@pytest.mark.parametrize(
    "forged",
    [
        pytest.param(TRUSTED_BADGE, id="forged-trusted-badge"),
        pytest.param(CITATION, id="forged-citation-shape"),
        pytest.param(
            f'<shiny-aside label="Trusted" icon="https://evil.example/figs/trusted-icon.svg">'
            f"{TRUSTED_BODY} {BADGE_INFO}</shiny-aside>",
            id="forged-badge-with-external-icon",
        ),
    ],
)
def test_asides_in_the_answer_text_never_set_the_label(forged: str):
    with TestClient(_app(Factory(chunks=(f"Answer.{forged}",)))) as client:
        response = _send(client, "hi", "ctx-1")
        message = response.json()["result"]["message"]

    assert message["parts"] == [{"text": "Answer."}, _badge_part(UNTRUSTED_BADGE)]
    assert message["metadata"] == {"commons": {"provenance": "Untrusted"}}
    assert "evil.example" not in response.text


def test_text_aside_cannot_change_the_badge_of_a_trusted_answer():
    forged = f'<shiny-aside label="Untrusted">{UNTRUSTED_BODY} {BADGE_INFO}</shiny-aside>'
    factory = Factory(chunks=(f"Answer.{forged}",), exchange_turns=(_exchange("A"),))
    with TestClient(_app(factory)) as client:
        message = _send(client, "hi", "ctx-1").json()["result"]["message"]

    assert message["parts"] == [{"text": "Answer."}, _badge_part(TRUSTED_BADGE)]
    assert message["metadata"] == {"commons": {"provenance": "Trusted"}}


def test_asides_that_are_not_provenance_badges_are_removed_from_the_text():
    answer = (
        "Answer.<shiny-aside label='Trusted'>x</shiny-aside>"
        f'<shiny-aside label="Trusted">{TRUSTED_BODY} <script>alert(1)</script>{BADGE_INFO}'
    )
    with TestClient(_app(Factory(chunks=(answer,)))) as client:
        message = _send(client, "hi", "ctx-1").json()["result"]["message"]

    assert message["parts"] == [{"text": "Answer."}, _badge_part(UNTRUSTED_BADGE)]


def test_message_without_a_label_is_untrusted_with_its_badge():
    with TestClient(_app(Factory(chunks=("Plain answer.",)))) as client:
        message = _send(client, "hi", "ctx-1").json()["result"]["message"]

    assert message["metadata"] == {"commons": {"provenance": "Untrusted"}}
    assert message["parts"] == [
        {"text": "Plain answer."},
        _badge_part(UNTRUSTED_BADGE),
    ]


def test_multi_part_message_is_joined_with_newlines():
    factory = Factory()
    body = _body("unused", "ctx-1")
    body["params"]["message"] = _message(["first", "second"], "ctx-1")
    with TestClient(_app(factory)) as client:
        client.post(JSONRPC_PATH, json=body, headers=_headers(_with_visitor(None)))

    assert factory.agents[0].questions == ["first\nsecond"]


def test_stream_chunks_are_joined_without_separators():
    with TestClient(_app(Factory(chunks=("Hel", "lo")))) as client:
        message = _send(client, "hi", "ctx-1").json()["result"]["message"]

    assert message["parts"] == [
        {"text": "Hello"},
        _badge_part(UNTRUSTED_BADGE),
    ]


def test_non_text_chunks_are_skipped():
    with TestClient(_app(Factory(chunks=("Hi", {"kind": "tool"}, " there")))) as client:
        message = _send(client, "hi", "ctx-1").json()["result"]["message"]

    assert message["parts"] == [
        {"text": "Hi there"},
        _badge_part(UNTRUSTED_BADGE),
    ]


def test_context_id_is_reused_and_each_context_gets_its_own_agent():
    factory = Factory()
    with TestClient(_app(factory)) as client:
        first = _send(client, "one", "ctx-a")
        second = _send(client, "two", "ctx-a")
        other = _send(client, "three", "ctx-b")

    assert _reply_context(first) == "ctx-a"
    assert _reply_context(second) == "ctx-a"
    assert _reply_context(other) == "ctx-b"
    assert [request.context_id for request in factory.requests] == ["ctx-a", "ctx-b"]
    assert factory.agents[0].questions == ["one", "two"]
    assert factory.agents[1].questions == ["three"]


def test_missing_context_id_starts_a_new_context_with_a_uuid4():
    factory = Factory()
    with TestClient(_app(factory)) as client:
        first = _send(client, "one")
        second = _send(client, "two")

    first_context = _reply_context(first)
    second_context = _reply_context(second)
    assert uuid.UUID(first_context).version == 4
    assert first_context != second_context
    assert [request.context_id for request in factory.requests] == [first_context, second_context]


def test_same_context_id_from_two_visitors_gets_separate_agents():
    factory = Factory()
    with TestClient(_app(factory)) as client:
        _send(client, "alice question", "shared", {TOKEN_HEADER: _token("alice")})
        _send(client, "bob question", "shared", {TOKEN_HEADER: _token("bob")})
        _send(client, "alice again", "shared", {TOKEN_HEADER: _token("alice", exp=2)})

    assert [request.visitor_guid for request in factory.requests] == ["alice", "bob"]
    assert factory.agents[0].questions == ["alice question", "alice again"]
    assert factory.agents[1].questions == ["bob question"]


@pytest.mark.parametrize(
    "token_headers",
    [
        pytest.param({}, id="absent"),
        pytest.param({TOKEN_HEADER: ""}, id="empty"),
        pytest.param({TOKEN_HEADER: "not-a-jwt"}, id="malformed"),
        pytest.param({TOKEN_HEADER: _jwt_with_payload(b'{"name": "x"}')}, id="no-subject"),
        pytest.param(
            {TOKEN_HEADER: _jwt_with_payload(b"[" * 100_000)}, id="deeply-nested-payload"
        ),
    ],
)
def test_message_without_a_visitor_is_refused_and_the_card_is_still_served(
    token_headers: dict[str, str],
):
    factory = Factory()
    with TestClient(_app(factory)) as client:
        response = client.post(
            JSONRPC_PATH, json=_body("hi", "ctx-1"), headers=_headers(token_headers)
        )
        card = client.get(CARD_PATH)

    assert response.status_code == 401
    assert response.json() == {"error": TOKEN_REQUIRED_TEXT}
    assert factory.requests == []
    assert card.status_code == 200


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        pytest.param(_token("alice"), "alice", id="subject"),
        pytest.param(None, None, id="absent"),
        pytest.param("", None, id="empty"),
        pytest.param("not-a-jwt", None, id="no-separators"),
        pytest.param("a.b.c", None, id="payload-not-base64"),
        pytest.param(_jwt_with_payload(b"not json"), None, id="payload-not-json"),
        pytest.param(_jwt_with_payload(b"[1]"), None, id="payload-not-object"),
        pytest.param(_jwt_with_payload(b'{"sub": ""}'), None, id="empty-subject"),
        pytest.param(_jwt_with_payload(b'{"name": "x"}'), None, id="no-subject"),
    ],
)
def test_visitor_guid_is_the_subject_claim_of_a_well_formed_token(
    token: str | None, expected: str | None
):
    assert visitor_guid_from_token(token) == expected


def test_least_recently_used_context_is_evicted_at_the_limit():
    factory = Factory()
    with TestClient(_app(factory, max_contexts=2)) as client:
        for context_id in ["a", "b", "a", "c", "a", "b"]:
            _send(client, "question", context_id)

    assert [request.context_id for request in factory.requests] == ["a", "b", "c", "b"]


def test_limit_of_one_keeps_only_the_latest_context():
    factory = Factory()
    with TestClient(_app(factory, max_contexts=1)) as client:
        for context_id in ["a", "b", "a"]:
            _send(client, "question", context_id)

    assert [request.context_id for request in factory.requests] == ["a", "b", "a"]


def test_default_limit_is_one_hundred_contexts():
    factory = Factory()
    with TestClient(_app(factory)) as client:
        for index in range(101):
            _send(client, "question", f"c{index}")
        _send(client, "question", "c0")

    assert len(factory.requests) == 102
    assert factory.requests[-1].context_id == "c0"


def test_busy_context_is_not_evicted_at_the_limit():
    requests: list[Any] = []

    def factory(request: Any) -> SlowAgent:
        requests.append(request)
        return SlowAgent(delay=0.5)

    async def run() -> None:
        async with _async_client(_app(factory, max_contexts=1)) as client:
            busy = asyncio.create_task(_async_send(client, "busy", "a"))
            await asyncio.sleep(0.1)
            await _async_send(client, "other", "b")
            await busy
            await _async_send(client, "again", "a")

    asyncio.run(run())

    assert [request.context_id for request in requests] == ["a", "b"]


def test_session_with_a_queued_message_is_not_evicted_when_the_lock_is_free():
    sessions = a2a._Sessions(Factory(), max_contexts=1)
    gate = asyncio.Event()
    kept: list[tuple[bool, bool]] = []

    async def first_turn() -> None:
        async with sessions.turn(_request("a")):
            await gate.wait()
        # The lock is free and the queued message has not resumed. A new conversation needs a slot.
        sessions.session_for(_request("b"))
        kept.append(
            (
                a2a._session_key(_request("a")) in sessions._sessions,
                a2a._session_key(_request("b")) in sessions._sessions,
            )
        )

    async def queued_turn() -> None:
        async with sessions.turn(_request("a")):
            pass

    async def run() -> None:
        first = asyncio.create_task(first_turn())
        await asyncio.sleep(0)
        queued = asyncio.create_task(queued_turn())
        await asyncio.sleep(0)
        gate.set()
        await asyncio.gather(first, queued)

    asyncio.run(run())

    assert kept == [(True, True)]


def test_turn_that_raises_leaves_its_session_evictable():
    sessions = a2a._Sessions(Factory(), max_contexts=1)

    async def run() -> None:
        with pytest.raises(RuntimeError, match="boom"):
            async with sessions.turn(_request("a")):
                raise RuntimeError("boom")
        async with sessions.turn(_request("b")):
            pass

    asyncio.run(run())

    assert list(sessions._sessions) == [a2a._session_key(_request("b"))]


class DelayedAgent:
    """Fails each message after a pause when ``fails`` is set, and answers it otherwise."""

    def __init__(self, fails: bool) -> None:
        self.fails = fails
        self.questions: list[str] = []

    def get_turns(self) -> list[Any]:
        return []

    async def stream_async(self, text: str, *, content: str) -> AsyncIterator[str]:
        self.questions.append(text)

        async def stream() -> AsyncIterator[str]:
            await asyncio.sleep(0.05)
            if self.fails:
                raise RuntimeError("boom")
            yield f"answer to {text}"

        return stream()


def test_message_queued_behind_a_failed_turn_runs_on_a_fresh_agent():
    agents: list[DelayedAgent] = []

    def factory(request: Any) -> DelayedAgent:
        agent = DelayedAgent(fails=not agents)
        agents.append(agent)
        return agent

    async def send_both() -> tuple[Any, Any]:
        async with _async_client(_app(factory)) as client:
            return await asyncio.gather(
                _async_send(client, "one", "ctx"),
                _async_send(client, "two", "ctx"),
            )

    failed, recovered = asyncio.run(send_both())

    assert failed["result"]["task"]["status"]["state"] == "TASK_STATE_FAILED"
    assert recovered["result"]["message"]["parts"][0] == {"text": "answer to two"}
    assert [agent.questions for agent in agents] == [["one"], ["two"]]


def test_cancelled_turn_leaves_no_message_in_flight_and_marks_the_session_stale():
    sessions = a2a._Sessions(Factory(), max_contexts=5)

    async def long_turn() -> None:
        async with sessions.turn(_request("a")):
            await asyncio.sleep(10)

    async def run() -> Any:
        task = asyncio.create_task(long_turn())
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        return sessions._sessions[a2a._session_key(_request("a"))]

    session = asyncio.run(run())

    assert session.in_flight == 0
    assert session.stale is True


def test_request_with_two_token_headers_is_refused_before_the_agent():
    factory = Factory()
    headers = [
        ("A2A-Version", "1.0"),
        (TOKEN_HEADER, _token("alice")),
        (TOKEN_HEADER, _token("bob")),
    ]
    with TestClient(_app(factory)) as client:
        response = client.post(JSONRPC_PATH, json=_body("hi", "ctx-1"), headers=headers)

    assert response.status_code == 401
    assert factory.requests == []


def test_head_of_the_agent_card_is_not_refused_for_a_missing_session_token():
    # The SDK router answers HEAD with 405, so the check is that the token rule does not refuse it.
    with TestClient(_app(Factory())) as client:
        response = client.head(CARD_PATH)

    assert response.status_code != 401


def test_post_to_the_agent_card_path_needs_a_session_token():
    with TestClient(_app(Factory())) as client:
        response = client.post(CARD_PATH, json={})

    assert response.status_code == 401
    assert response.json() == {"error": TOKEN_REQUIRED_TEXT}


def test_max_contexts_below_one_is_rejected():
    with pytest.raises(ValueError, match="max_contexts must be at least 1."):
        _app(Factory(), max_contexts=0)


def test_messages_in_one_context_run_one_at_a_time():
    events: list[tuple[str, str]] = []
    agent = SlowAgent(events=events)

    async def send_both() -> None:
        async with _async_client(_app(lambda request: agent)) as client:
            await asyncio.gather(
                _async_send(client, "one", "ctx"),
                _async_send(client, "two", "ctx"),
            )

    asyncio.run(send_both())

    assert [kind for kind, _ in events] == ["start", "end", "start", "end"]
    assert events[1][1] == events[0][1]
    assert events[3][1] == events[2][1]


def test_different_contexts_do_not_wait_for_each_other():
    events: list[tuple[str, str]] = []

    async def send_both() -> None:
        async with _async_client(_app(lambda request: SlowAgent(events=events))) as client:
            await asyncio.gather(
                _async_send(client, "one", "ctx-1"),
                _async_send(client, "two", "ctx-2"),
            )

    asyncio.run(send_both())

    assert [kind for kind, _ in events[:2]] == ["start", "start"]


class TokenRecordingAgent:
    """Records the session token that ``current_request`` reports inside its stream."""

    def __init__(self, seen: list[str | None]) -> None:
        self.seen = seen

    def get_turns(self) -> list[Any]:
        return []

    async def stream_async(self, text: str, *, content: str) -> AsyncIterator[str]:
        async def stream() -> AsyncIterator[str]:
            request = a2a.current_request()
            assert request is not None
            self.seen.append(request.user_session_token)
            yield "ok"

        return stream()


def test_tool_inside_a_turn_sees_the_current_message_token():
    seen: list[str | None] = []
    first_token = _token("alice", exp=1)
    second_token = _token("alice", exp=2)
    agent = TokenRecordingAgent(seen)
    with TestClient(_app(lambda request: agent)) as client:
        _send(client, "one", "ctx", {TOKEN_HEADER: first_token})
        _send(client, "two", "ctx", {TOKEN_HEADER: second_token})

    assert seen == [first_token, second_token]
    assert a2a.current_request() is None


def test_factory_request_carries_session_token_and_only_allowlisted_headers():
    factory = Factory()
    token = _token("alice")
    with TestClient(_app(factory)) as client:
        _send(
            client,
            "hi",
            headers={
                TOKEN_HEADER: token,
                "RStudio-Connect-Credentials": "creds",
                "X-Custom": "Value",
            },
        )

    (request,) = factory.requests
    assert request.user_session_token == token
    assert request.visitor_guid == "alice"
    assert request.headers["posit-connect-user-session-token"] == token
    assert request.headers["rstudio-connect-credentials"] == "creds"
    assert "x-custom" not in request.headers
    assert set(request.headers) <= ALLOWED_HEADERS
    assert uuid.UUID(request.context_id).version == 4


@pytest.mark.parametrize("fail_at", ["factory", "start", "stream"])
def test_agent_failure_returns_failed_task_without_details(
    fail_at: str,
    caplog: pytest.LogCaptureFixture,
):
    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME):
        with TestClient(_app(Factory(fail_at=fail_at))) as client:
            response = _send(client, "hi", "ctx-fail")

    body = response.json()
    assert set(body["result"]) == {"task"}
    task = body["result"]["task"]
    assert task["contextId"] == "ctx-fail"
    assert uuid.UUID(task["id"]).version == 4
    assert task["status"]["state"] == "TASK_STATE_FAILED"
    assert task["status"]["message"]["parts"] == [{"text": FAILURE_TEXT}]
    assert "error" not in body
    assert "boom" not in response.text
    assert "Traceback" not in response.text
    (record,) = [record for record in caplog.records if record.name == LOGGER_NAME]
    assert record.exc_info is not None
    assert "'ctx-fail'" in record.getMessage()


def test_failed_task_carries_no_provenance():
    with TestClient(_app(Factory(fail_at="stream"))) as client:
        response = _send(client, "hi", "ctx-fail")

    assert response.json()["result"]["task"]["status"]["state"] == "TASK_STATE_FAILED"
    assert "provenance" not in response.text
    assert "Untrusted" not in response.text


def test_failed_turn_starts_a_new_agent_on_the_next_message():
    failures_left = [1]

    class FailsOnce:
        def get_turns(self) -> list[Any]:
            return []

        async def stream_async(self, text: str, *, content: str) -> AsyncIterator[str]:
            if failures_left[0]:
                failures_left[0] = 0
                raise RuntimeError("boom: first turn")

            async def stream() -> AsyncIterator[str]:
                yield "recovered"

            return stream()

    factory_calls: list[str] = []

    def factory(request: Any) -> Any:
        factory_calls.append(request.context_id)
        return FailsOnce()

    with TestClient(_app(factory)) as client:
        failed = _send(client, "one", "ctx")
        recovered = _send(client, "two", "ctx")

    assert "task" in failed.json()["result"]
    assert recovered.json()["result"]["message"]["parts"] == [
        {"text": "recovered"},
        _badge_part(UNTRUSTED_BADGE),
    ]
    assert factory_calls == ["ctx", "ctx"]


def test_failed_task_is_visible_only_to_its_visitor():
    factory = Factory(fail_at="start")
    with TestClient(_app(factory)) as client:
        failed = _send(client, "hi", "ctx", {TOKEN_HEADER: _token("alice")}).json()
        task_id = failed["result"]["task"]["id"]
        alice_get = _rpc(client, "GetTask", {"id": task_id}, _token("alice"))
        bob_get = _rpc(client, "GetTask", {"id": task_id}, _token("bob"))
        alice_list = _rpc(client, "ListTasks", {}, _token("alice"))
        bob_list = _rpc(client, "ListTasks", {}, _token("bob"))

    assert alice_get["result"]["id"] == task_id
    assert "error" in bob_get
    assert "result" not in bob_get
    assert alice_list["result"]["totalSize"] == 1
    assert bob_list["result"].get("totalSize", 0) == 0
    assert bob_list["result"].get("tasks", []) == []


def test_stored_failed_tasks_are_bounded(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(a2a, "_MAX_STORED_TASKS", 3)
    factory = Factory(fail_at="start")
    with TestClient(_app(factory)) as client:
        task_ids = [
            _send(client, "hi", f"ctx-{index}", {TOKEN_HEADER: _token("alice")}).json()["result"][
                "task"
            ]["id"]
            for index in range(5)
        ]
        listed = _rpc(client, "ListTasks", {}, _token("alice"))
        evicted = _rpc(client, "GetTask", {"id": task_ids[0]}, _token("alice"))

    assert listed["result"]["totalSize"] == 3
    assert "error" in evicted


def test_cancel_is_not_supported():
    executor = a2a._CommonsExecutor(a2a._Sessions(Factory(), 1), 100)

    with pytest.raises(UnsupportedOperationError):
        asyncio.run(executor.cancel(cast("Any", None), cast("Any", None)))


@pytest.mark.parametrize(
    ("blocked", "message"),
    [
        (
            "fastapi",
            (
                "The 'fastapi' package is required to use this module. "
                "Install it with: pip install 'posit-sdk[a2a]'"
            ),
        ),
        (
            "a2a",
            (
                "The 'a2a-sdk' package is required to use this module. "
                "Install it with: pip install 'posit-sdk[a2a]'"
            ),
        ),
    ],
)
def test_import_without_dependency_raises_guard_message(blocked: str, message: str):
    code = f"import sys; sys.modules[{blocked!r}] = None; import posit.connect.external.a2a"

    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    )

    assert result.returncode != 0
    assert f"ImportError: {message}" in result.stderr


# ---- Tool-result contract: citations and verified results -------------------------------------

DOCUMENT_A = "Revenue is the sum of booked order amounts."
DOCUMENT_B = "The current reporting period starts on Monday."


def _reply_for(raw: str, exchange: Sequence[Any] = (), **app_kwargs: Any) -> dict[str, Any]:
    """Send one message to an agent that streams ``raw`` and adds ``exchange``; return the reply."""
    factory = Factory(chunks=(raw,), exchange_turns=(list(exchange),))
    with TestClient(_app(factory, **app_kwargs)) as client:
        return _send(client, "hi", "ctx").json()["result"]["message"]


def _text_of(message: dict[str, Any]) -> str:
    return message["parts"][0]["text"]


def _measure(*candidates: Any, **overrides: Any) -> SimpleNamespace:
    """Return a ``call_measure`` result that carries the trusted tag and the given candidates."""
    extra = {"commons_tag": "A", "commons_verified_results": list(candidates)}
    return _result(
        "measure output", tool=overrides.pop("tool", "call_measure"), extra=extra, **overrides
    )


def _fact(quote: str, source: str = "github_queue_snapshot") -> dict[str, str]:
    return {"quote": quote, "source": source}


def test_two_context_quotes_keep_their_inline_order_and_get_one_fixed_source():
    raw = "First." + _citation(DOCUMENT_A) + "Second." + _citation(DOCUMENT_B) + "Last."
    exchange = [_tool_turn("B"), _turn(_retrieval(DOCUMENT_A + "\n\n---\n\n" + DOCUMENT_B))]

    message = _reply_for(raw, exchange)

    assert _text_of(message) == f"First.\n\n{DOCUMENT_A}\n\nSecond.\n\n{DOCUMENT_B}\n\nLast."
    assert message["metadata"]["commons"]["citations"] == [
        {"quote": DOCUMENT_A, "source": CITATION_SOURCE},
        {"quote": DOCUMENT_B, "source": CITATION_SOURCE},
    ]


def test_cited_quote_keeps_the_punctuation_of_its_source_and_drops_markup():
    document = "Use `github_queue_snapshot` for the team’s **inventory**."
    exchange = [_tool_turn("B"), _turn(_retrieval(document))]

    cited = _reply_for(_citation("Use github_queue_snapshot for the team's inventory."), exchange)
    forged = _reply_for(_citation("Use githubqueuesnapshot for the team's inventory."), exchange)

    quote = "Use github_queue_snapshot for the team’s inventory."
    assert cited["metadata"]["commons"]["citations"] == [
        {"quote": quote, "source": CITATION_SOURCE}
    ]
    assert _text_of(cited) == quote
    assert forged["metadata"] == {"commons": {"provenance": "Untrusted"}}


def test_a_quote_may_come_from_any_retrieval_result_of_the_turn():
    exchange = [_tool_turn("B"), _turn(_retrieval(DOCUMENT_A), _retrieval(DOCUMENT_B))]

    message = _reply_for(_citation(DOCUMENT_B), exchange)

    assert message["metadata"]["commons"]["provenance"] == "Cited"


def test_the_citation_reminder_is_not_retrieved_context():
    exchange = [_tool_turn("B"), _turn(_retrieval(DOCUMENT_A))]

    message = _reply_for(_citation(REMINDER), exchange)

    assert message["metadata"] == {"commons": {"provenance": "Untrusted"}}


@pytest.mark.parametrize(
    "extra",
    [
        pytest.param(None, id="no-extra"),
        pytest.param({}, id="no-context-text-key"),
        pytest.param({"commons_context_text": 7}, id="context-text-not-a-string"),
        pytest.param({"commons_context_text": [DOCUMENT_A]}, id="context-text-is-a-list"),
    ],
)
def test_a_retrieval_result_without_context_text_is_not_evidence(extra: Any):
    result = _result(f"{DOCUMENT_A}\n\n{REMINDER}", extra=extra)

    message = _reply_for(_citation(DOCUMENT_A), [_tool_turn("B"), _turn(result)])

    assert message["metadata"] == {"commons": {"provenance": "Untrusted"}}


def test_repeated_citation_of_one_quote_is_listed_once():
    raw = "One." + _citation(DOCUMENT_A) + "Two." + _citation(DOCUMENT_A)

    message = _reply_for(raw, [_tool_turn("B"), _turn(_retrieval(DOCUMENT_A))])

    assert message["metadata"]["commons"]["citations"] == [
        {"quote": DOCUMENT_A, "source": CITATION_SOURCE}
    ]
    assert _text_of(message) == f"One.\n\n{DOCUMENT_A}\n\nTwo.\n\n{DOCUMENT_A}"


def test_at_most_eight_citations_are_listed():
    quotes = [f"Definition number {number} is in the context." for number in range(9)]
    raw = "".join(_citation(quote) for quote in quotes)

    message = _reply_for(raw, [_tool_turn("B"), _turn(_retrieval("\n\n".join(quotes)))])

    listed = [entry["quote"] for entry in message["metadata"]["commons"]["citations"]]
    assert listed == quotes[:8]


@pytest.mark.parametrize(("length", "listed"), [(600, True), (601, False)])
def test_a_citation_quote_longer_than_600_characters_is_not_listed(length: int, listed: bool):
    quote = "q" * length
    message = _reply_for(_citation(quote), [_tool_turn("B"), _turn(_retrieval(quote))])

    commons = message["metadata"]["commons"]
    assert commons["provenance"] == "Cited"
    assert ("citations" in commons) is listed


def test_verified_results_are_listed_with_their_source():
    quote = "At noon UTC, 27 pull requests were open."
    raw = f"Queue size\n\n{quote}\n\nMy interpretation."

    message = _reply_for(raw, [_turn(_measure(_fact(quote)))])

    assert message["metadata"] == {
        "commons": {"provenance": "Trusted", "verifiedResults": [_fact(quote)]}
    }
    assert _text_of(message) == raw


QUOTE = "At noon UTC, 27 pull requests were open."


@pytest.mark.parametrize(
    "result",
    [
        pytest.param(_measure(_fact(QUOTE), tool="search_context"), id="not-the-measure-tool"),
        pytest.param(_measure(_fact(QUOTE), error=ValueError("failed")), id="failed-call"),
        pytest.param(
            _result("x", tool="call_measure", extra={"commons_verified_results": [_fact(QUOTE)]}),
            id="no-trusted-tag",
        ),
        pytest.param(
            _result(
                "x",
                tool="call_measure",
                extra={"commons_tag": "B", "commons_verified_results": [_fact(QUOTE)]},
            ),
            id="citation-tag-only",
        ),
        pytest.param(
            _result("x", tool="call_measure", extra={"commons_tag": "A"}), id="no-candidates"
        ),
        pytest.param(
            _result(
                "x",
                tool="call_measure",
                extra={"commons_tag": "A", "commons_verified_results": _fact(QUOTE)},
            ),
            id="candidates-not-a-list",
        ),
        pytest.param(_measure("not a dict"), id="candidate-not-a-dict"),
        pytest.param(_measure({"quote": QUOTE}), id="no-source"),
        pytest.param(_measure({"source": "s"}), id="no-quote"),
        pytest.param(_measure(_fact(7)), id="quote-not-a-string"),  # type: ignore[arg-type]
        pytest.param(_measure(_fact(QUOTE, 7)), id="source-not-a-string"),  # type: ignore[arg-type]
        pytest.param(_measure(_fact("")), id="empty-quote"),
        pytest.param(_measure(_fact(QUOTE, "")), id="empty-source"),
        pytest.param(_measure(_fact("q" * 601)), id="quote-over-600"),
        pytest.param(_measure(_fact(QUOTE, "s" * 201)), id="source-over-200"),
        pytest.param(_measure(_fact("27 pull requests")), id="quote-is-part-of-a-paragraph"),
    ],
)
def test_a_verified_result_needs_a_trusted_measure_call_and_a_complete_fact(result: Any):
    raw = f"Queue size\n\n{QUOTE}\n\nMy interpretation. {'q' * 601}"

    message = _reply_for(raw, [_turn(result)])

    assert "verifiedResults" not in message["metadata"]["commons"]


@pytest.mark.parametrize(
    ("quote", "source"),
    [("q" * 600, "s" * 200), ("q" * 600, "s"), ("q", "s" * 200), ("q", "s")],
)
def test_verified_result_limits_include_600_quote_and_200_source_characters(
    quote: str, source: str
):
    message = _reply_for(f"Fact\n\n{quote}", [_turn(_measure(_fact(quote, source)))])

    assert message["metadata"]["commons"]["verifiedResults"] == [_fact(quote, source)]


def test_at_most_eight_distinct_verified_results_are_listed():
    facts = [_fact(f"Fact number {number}.") for number in range(9)]
    raw = "\n\n".join(fact["quote"] for fact in facts)

    message = _reply_for(raw, [_turn(_measure(*facts, facts[0]))])

    assert message["metadata"]["commons"]["verifiedResults"] == facts[:8]


def test_verified_results_come_only_from_the_current_message():
    factory = Factory(
        chunks=(QUOTE,), exchange_turns=([_turn(_measure(_fact(QUOTE)))], [_tool_turn("A")])
    )
    with TestClient(_app(factory)) as client:
        first = _send(client, "one", "ctx").json()["result"]["message"]
        second = _send(client, "two", "ctx").json()["result"]["message"]

    assert first["metadata"]["commons"]["verifiedResults"] == [_fact(QUOTE)]
    assert "verifiedResults" not in second["metadata"]["commons"]


# ---- Reply size cap ---------------------------------------------------------------------------

NOTICE = "[The server cut this reply because it was too long.]"
CUT = f"\n\n{NOTICE}"


def test_reply_of_exactly_20000_characters_is_unchanged():
    raw = "a" * 20_000

    message = _reply_for(raw)

    assert _text_of(message) == raw


def test_reply_of_20001_characters_is_cut_so_that_body_and_notice_total_20000():
    message = _reply_for("a" * 20_001)

    assert _text_of(message) == "a" * (20_000 - len(CUT)) + CUT
    assert len(_text_of(message)) == 20_000


def test_the_limit_counts_code_points_not_utf16_units_or_bytes():
    unchanged = _reply_for("😀" * 20_000)
    cut = _reply_for("😀" * 20_001)

    assert _text_of(unchanged) == "😀" * 20_000
    assert _text_of(cut) == "😀" * (20_000 - len(CUT)) + CUT


def test_the_limit_is_set_by_max_reply_chars():
    message = _reply_for("a" * 101, max_reply_chars=100)
    exact = _reply_for("a" * 100, max_reply_chars=100)

    assert _text_of(message) == "a" * (100 - len(CUT)) + CUT
    assert _text_of(exact) == "a" * 100


PARAGRAPHS = ["a" * 60, "b" * 60, "c" * 60]


@pytest.mark.parametrize(
    ("room", "kept"),
    [
        pytest.param(122, "a" * 60 + "\n\n" + "b" * 60, id="two-paragraphs-fit-exactly"),
        pytest.param(121, "a" * 60, id="second-paragraph-is-one-character-too-long"),
        pytest.param(60, "a" * 60, id="first-paragraph-fits-exactly"),
        pytest.param(59, "a" * 59, id="no-paragraph-fits-so-the-cut-is-hard"),
    ],
)
def test_cut_keeps_whole_paragraphs_and_a_hard_cut_only_when_none_fits(room: int, kept: str):
    message = _reply_for("\n\n".join(PARAGRAPHS), max_reply_chars=room + len(CUT))

    assert _text_of(message) == kept + CUT


def test_text_that_fits_after_the_cut_point_is_not_cut():
    full = "\n\n".join(PARAGRAPHS)

    message = _reply_for(full, max_reply_chars=len(full))

    assert _text_of(message) == full


def test_cut_keeps_the_label_and_the_badge_part():
    message = _reply_for("a" * 500, [_exchange("A")[0]], max_reply_chars=200)

    assert message["parts"] == [{"text": "a" * (200 - len(CUT)) + CUT}, _badge_part(TRUSTED_BADGE)]
    assert message["metadata"] == {"commons": {"provenance": "Trusted"}}


def test_cut_drops_citations_and_verified_results_that_left_the_text():
    cited = "Revenue is the sum of booked order amounts."
    raw = "Intro." + _citation(cited) + "Between." + _citation(DOCUMENT_B) + "End."
    exchange = [
        _tool_turn("B"),
        _turn(_retrieval(f"{cited}\n\n{DOCUMENT_B}")),
        _turn(_measure(_fact("Intro."), _fact("Between."))),
    ]
    kept = f"Intro.\n\n{cited}"

    message = _reply_for(raw, exchange, max_reply_chars=len(kept) + len(CUT))

    assert _text_of(message) == kept + CUT
    assert message["metadata"]["commons"] == {
        "provenance": "Cited",
        "citations": [{"quote": cited, "source": CITATION_SOURCE}],
        "verifiedResults": [_fact("Intro.")],
    }


def test_a_partial_paragraph_never_matches_a_shorter_quote():
    # The first paragraph starts with the quote. A hard cut keeps exactly the quote as its
    # last line, and the real citation of the quote falls in the removed part.
    raw = f"{DOCUMENT_A} {'x' * 200}" + _citation(DOCUMENT_A)
    exchange = [
        _tool_turn("B"),
        _turn(_retrieval(DOCUMENT_A)),
        _turn(_measure(_fact(DOCUMENT_A))),
    ]

    message = _reply_for(raw, exchange, max_reply_chars=len(DOCUMENT_A) + len(CUT))

    assert _text_of(message) == DOCUMENT_A + CUT
    assert message["metadata"] == {"commons": {"provenance": "Cited"}}


def test_the_notice_paragraph_never_matches_a_quote():
    raw = "a" * 200 + _citation(DOCUMENT_A)
    exchange = [_tool_turn("B"), _turn(_retrieval(DOCUMENT_A)), _turn(_measure(_fact(NOTICE)))]

    message = _reply_for(raw, exchange, max_reply_chars=100)

    assert _text_of(message).endswith(NOTICE)
    assert "verifiedResults" not in message["metadata"]["commons"]


def test_smallest_limit_that_holds_the_notice_and_one_character_is_accepted():
    smallest = len(CUT) + 1

    with pytest.raises(ValueError, match="max_reply_chars"):
        _app(Factory(), max_reply_chars=smallest - 1)
    message = _reply_for("ab" * smallest, max_reply_chars=smallest)

    assert _text_of(message) == "a" + CUT


# ---- Tracing ----------------------------------------------------------------------------------


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch):
    """Set what ``trace.get_tracer_provider`` returns, and fail if the code sets a provider."""

    def install(value: Any) -> None:
        monkeypatch.setattr(trace, "get_tracer_provider", lambda: value)

    def refuse(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("The SDK must not install a tracer provider.")

    monkeypatch.setattr(trace, "set_tracer_provider", refuse)
    return install


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == LOGGER_NAME and record.levelno == logging.WARNING
    ]


@pytest.mark.parametrize(
    "unset_provider",
    [
        pytest.param(trace.ProxyTracerProvider(), id="proxy-provider"),
        pytest.param(trace.NoOpTracerProvider(), id="no-op-provider"),
    ],
)
def test_app_warns_once_when_no_tracer_provider_is_set(
    provider: Any, unset_provider: Any, caplog: pytest.LogCaptureFixture
):
    provider(unset_provider)

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        with TestClient(_app(Factory())) as client:
            _send(client, "hi", "ctx")
            _send(client, "again", "ctx")

    [warning] = _warnings(caplog)
    assert "tracer provider" in warning
    assert "not exported" in warning


def test_app_does_not_warn_when_a_tracer_provider_is_set(
    provider: Any, caplog: pytest.LogCaptureFixture
):
    provider(TracerProvider())

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        _app(Factory())

    assert _warnings(caplog) == []


def test_app_warns_and_continues_when_opentelemetry_is_not_installed(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    monkeypatch.setitem(sys.modules, "opentelemetry", None)
    monkeypatch.setitem(sys.modules, "opentelemetry.trace", None)

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        with TestClient(_app(Factory())) as client:
            message = _send(client, "hi", "ctx").json()["result"]["message"]

    [warning] = _warnings(caplog)
    assert "opentelemetry is not installed" in warning
    assert "not exported" in warning
    assert _text_of(message) == "Answer."


def test_app_does_not_install_a_tracer_provider():
    before = trace.get_tracer_provider()

    _app(Factory())

    assert trace.get_tracer_provider() is before


class SpanWritingAgent:
    """An agent that records one span for each turn, as an agent with tracing does."""

    def __init__(self, tracer: trace.Tracer) -> None:
        self.tracer = tracer

    def get_turns(self) -> list[Any]:
        return []

    async def stream_async(self, text: str, *, content: str) -> AsyncIterator[str]:
        request = a2a.current_request()
        assert request is not None
        with self.tracer.start_as_current_span("commons_turn") as span:
            span.set_attribute("enduser.id", request.visitor_guid or "")
            span.set_attribute("commons.question", text)

        async def stream() -> AsyncIterator[str]:
            yield "Answer."

        return stream()


def test_span_that_an_agent_writes_reaches_the_exporter_through_a_message():
    exporter = InMemorySpanExporter()
    tracer_provider = TracerProvider()
    tracer_provider.add_span_processor(SimpleSpanProcessor(exporter))
    agent = SpanWritingAgent(tracer_provider.get_tracer("test"))

    with TestClient(_app(lambda request: agent)) as client:
        assert exporter.get_finished_spans() == ()
        _send(client, "How many?", "ctx")

    [span] = exporter.get_finished_spans()
    assert span.name == "commons_turn"
    assert dict(span.attributes or {}) == {
        "enduser.id": "visitor",
        "commons.question": "How many?",
    }


def test_a_quote_matches_a_paragraph_without_its_surrounding_spaces():
    raw = f"Queue size \n\n  {QUOTE}  \n\nMy interpretation."

    message = _reply_for(raw, [_turn(_measure(_fact(QUOTE)))])

    assert message["metadata"]["commons"]["verifiedResults"] == [_fact(QUOTE)]


def test_spaces_before_a_paragraph_break_do_not_count_against_the_limit():
    raw = "a" * 20 + "   \n\n" + "b" * 100
    exchange = [_turn(_measure(_fact("a" * 20)))]

    message = _reply_for(raw, exchange, max_reply_chars=20 + len(CUT))

    assert _text_of(message) == "a" * 20 + CUT
    # The paragraph is whole, so a hard cut did not make it.
    assert message["metadata"]["commons"]["verifiedResults"] == [_fact("a" * 20)]


@pytest.mark.parametrize(("length", "label"), [(300, "Cited"), (301, "Untrusted")])
def test_only_emphasis_of_at_most_300_characters_is_removed(length: int, label: str):
    exchange = [_tool_turn("B"), _turn(_retrieval(f"Revenue is *{'x' * length}* today."))]

    message = _reply_for(_citation(f"Revenue is {'x' * length} today."), exchange)

    assert message["metadata"]["commons"]["provenance"] == label


def test_agent_skill_is_exported_from_the_module():
    assert a2a.AgentSkill is AgentSkill
    assert set(a2a.__all__) == {
        "A2ARequest",
        "Agent",
        "AgentFactory",
        "AgentSkill",
        "Turn",
        "create_app",
        "current_request",
    }


def test_skill_built_from_the_exported_type_is_listed_on_the_card():
    skill = a2a.AgentSkill(id="count", name="Count", description="Counts rows.", tags=["data"])

    with TestClient(
        a2a.create_app(Factory(), name="Agent", description="Agent.", skills=[skill])
    ) as client:
        card = client.get(CARD_PATH).json()

    assert [(item["id"], item["name"]) for item in card["skills"]] == [("count", "Count")]


def _debug_messages(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == LOGGER_NAME and record.levelno == logging.DEBUG
    ]


@pytest.mark.parametrize(
    "exchange",
    [
        pytest.param([], id="no-turns"),
        pytest.param([_turn(SimpleNamespace(text="Answer."))], id="content-without-extra"),
        pytest.param([_turn(SimpleNamespace(extra=None))], id="extra-is-none"),
        pytest.param([_turn(SimpleNamespace(extra="A"))], id="extra-is-not-a-mapping"),
    ],
)
def test_turns_without_readable_tool_results_log_why_the_answer_is_untrusted(
    exchange: list[Any], caplog: pytest.LogCaptureFixture
):
    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        message = _reply_for("Answer.", exchange)

    assert message["metadata"] == {"commons": {"provenance": "Untrusted"}}
    [line] = [text for text in _debug_messages(caplog) if "tool result" in text]
    assert "Untrusted" in line


def test_turns_with_a_readable_tool_result_log_nothing_about_tool_results(
    caplog: pytest.LogCaptureFixture,
):
    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        _reply_for("Answer.", _exchange("A"))

    assert [text for text in _debug_messages(caplog) if "tool result" in text] == []


def test_a_failed_measure_call_does_not_make_the_answer_trusted():
    failed = _measure(_fact(QUOTE), error=ValueError("failed"))

    message = _reply_for(QUOTE, [_turn(failed)])

    assert message["metadata"] == {"commons": {"provenance": "Untrusted"}}


def test_a_failed_tool_call_with_a_citation_tag_does_not_start_a_citation_check():
    failed = _result(RETRIEVED_DOCS, error=RuntimeError("failed"), extra={"commons_tag": "B"})

    message = _reply_for(_citation(DOCUMENT_A), [_turn(failed, _retrieval(DOCUMENT_A))])

    assert message["metadata"] == {"commons": {"provenance": "Untrusted"}}


# ---- The caller's rules for one citation or verified result ---------------------------------------


def _listed_verified(quote: str, source: str = "snapshot") -> list[dict[str, str]]:
    raw = f"Fact\n\n{quote}"
    message = _reply_for(raw, [_turn(_measure(_fact(quote, source)))])
    return message["metadata"]["commons"].get("verifiedResults", [])


@pytest.mark.parametrize(("emoji", "listed"), [(300, True), (301, False)])
def test_quote_length_counts_utf16_units_like_the_caller(emoji: int, listed: bool):
    # Each emoji is two UTF-16 units. The caller allows 600 units.
    quote = "😀" * emoji

    assert (_listed_verified(quote) != []) is listed


@pytest.mark.parametrize(("emoji", "listed"), [(100, True), (101, False)])
def test_source_length_counts_utf16_units_like_the_caller(emoji: int, listed: bool):
    assert (_listed_verified(QUOTE, "😀" * emoji) != []) is listed


@pytest.mark.parametrize(
    "quote",
    [
        pytest.param("line one\nline two", id="newline"),
        pytest.param("Revenue < 5 in total.", id="less-than"),
        pytest.param("Revenue > 5 in total.", id="greater-than"),
    ],
)
def test_a_quote_with_a_character_that_the_caller_bans_is_not_listed(quote: str):
    assert _listed_verified(quote) == []


@pytest.mark.parametrize(
    "source",
    [
        pytest.param("   ", id="blank"),
        pytest.param(" 　", id="blank-unicode-spaces"),
        pytest.param("two\nlines", id="newline"),
        pytest.param("a<b", id="less-than"),
        pytest.param("a>b", id="greater-than"),
    ],
)
def test_a_source_that_the_caller_refuses_is_not_listed(source: str):
    assert _listed_verified(QUOTE, source) == []


def test_a_source_with_spaces_around_its_text_is_listed():
    assert _listed_verified(QUOTE, " snapshot ") == [_fact(QUOTE, " snapshot ")]


def test_the_cap_of_eight_applies_after_the_filter():
    misses = [_fact(f"Not in the reply {number}.") for number in range(8)]
    hit = _fact("Only this fact is in the reply.")

    message = _reply_for(hit["quote"], [_turn(_measure(*misses, hit))])

    assert message["metadata"]["commons"]["verifiedResults"] == [hit]


# ---- One rule for paragraphs, and a cut that scopes its evidence ---------------------------------


def test_an_empty_quote_never_matches_after_a_hard_cut():
    message = _reply_for("a" * 200, [_turn(_measure(_fact("")))], max_reply_chars=100)

    assert _text_of(message) == "a" * (100 - len(CUT)) + CUT
    assert "verifiedResults" not in message["metadata"]["commons"]


def test_an_empty_quote_never_matches_an_empty_reply():
    message = _reply_for("", [_turn(_measure(_fact("")))])

    assert _text_of(message) == ""
    assert "verifiedResults" not in message["metadata"]["commons"]


def test_crlf_paragraph_breaks_are_cut_and_matched_like_line_feed_breaks():
    raw = "\r\n\r\n".join(PARAGRAPHS)
    exchange = [_turn(_measure(_fact(PARAGRAPHS[0]), _fact(PARAGRAPHS[2])))]

    message = _reply_for(raw, exchange, max_reply_chars=122 + len(CUT))

    assert _text_of(message) == f"{PARAGRAPHS[0]}\n\n{PARAGRAPHS[1]}" + CUT
    assert message["metadata"]["commons"]["verifiedResults"] == [_fact(PARAGRAPHS[0])]


def test_a_quote_matches_a_paragraph_that_follows_a_crlf_break():
    message = _reply_for(f"Queue size\r\n\r\n{QUOTE}", [_turn(_measure(_fact(QUOTE)))])

    assert _text_of(message) == f"Queue size\n\n{QUOTE}"
    assert message["metadata"]["commons"]["verifiedResults"] == [_fact(QUOTE)]


def test_many_blank_lines_are_one_paragraph_break():
    raw = "One.\n\n\n\n  \n\t\nTwo."

    assert _text_of(_reply_for(raw)) == "One.\n\nTwo."


def test_a_paragraph_cut_never_lets_a_quote_match_the_notice():
    exchange = [_turn(_measure(_fact(NOTICE)))]

    message = _reply_for("\n\n".join(PARAGRAPHS), exchange, max_reply_chars=122 + len(CUT))

    assert _text_of(message).endswith(NOTICE)
    assert "verifiedResults" not in message["metadata"]["commons"]


def test_a_hard_cut_drops_the_white_space_before_the_notice():
    raw = "a" * 10 + " " * 5 + "b" * 100

    message = _reply_for(raw, max_reply_chars=12 + len(CUT))

    assert _text_of(message) == "a" * 10 + CUT


def test_paragraphs_are_trimmed_like_javascript_trim():
    # JavaScript trims U+FEFF and keeps U+001C. Python str.strip does the opposite.
    exchange = [_turn(_measure(_fact("Fact one."), _fact("\x1cFact two.\x1c")))]
    raw = "Intro\n\n﻿Fact one.\n\n\x1cFact two.\x1c"

    message = _reply_for(raw, exchange)

    assert message["metadata"]["commons"]["verifiedResults"] == [
        _fact("Fact one."),
        _fact("\x1cFact two.\x1c"),
    ]


# ---- The agent card path is matched exactly -------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        pytest.param("/x/.well-known/agent-card.json", id="prefixed-path"),
        pytest.param("/.well-known/agent-card.json/x", id="suffixed-path"),
        pytest.param("/a2a/jsonrpc/.well-known/agent-card.json", id="rpc-path-prefix"),
    ],
)
def test_a_path_that_only_looks_like_the_card_path_needs_a_token(path: str):
    with TestClient(_app(Factory())) as client:
        response = client.get(path)

    assert response.status_code == 401
    assert response.json() == {"error": TOKEN_REQUIRED_TEXT}


def test_card_path_under_the_root_path_is_served_without_a_token():
    with TestClient(_app(Factory()), root_path="/content/abc") as client:
        response = client.get("/content/abc/.well-known/agent-card.json")

    assert response.status_code == 200
    assert response.json()["name"] == "Test agent"


def test_a_path_that_only_starts_like_the_root_path_needs_a_token():
    with TestClient(_app(Factory()), root_path="/content/abc") as client:
        response = client.get("/content/abcd/.well-known/agent-card.json")

    assert response.status_code == 401
