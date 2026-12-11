"""Serve a Commons agent over the Agent2Agent (A2A) protocol.

`create_app` returns a FastAPI application with an agent card and a JSON-RPC endpoint. Each
conversation, identified by the visitor and the A2A context, has its own agent. The agent factory
builds it when the conversation first sends a message.

Routes
------
``GET /.well-known/agent-card.json``
    The agent card. Its public URLs come from the request. See `create_app`.
``POST /a2a/jsonrpc``
    The JSON-RPC endpoint. The ``SendMessage`` method starts an agent turn.

Tool results
------------
The server reads three keys in the ``extra`` mapping of the tool results that a turn added. This
list is the whole contract. A result that lacks a key is not an error. The server then treats the
result as if it carried no evidence. When an exchange has no tool result with an ``extra``
mapping, the server logs one debug line, so that you can see why the answer is Untrusted.

``commons_tag``
    A ``str``: ``"A"`` or ``"B"``. ``"A"`` means that the result comes from a trusted calculation.
    ``"B"`` means that the answer must cite its source. A citation counts only when a result of the
    same turn carries ``"B"``, so an answer that cites context without such a result is Untrusted.
    Commons writes this key: ``call_measure`` writes ``"A"``, and ``run_sql`` and ``run_python``
    write ``"B"``. An application tool can write it too. The server ignores any other value.
``commons_context_text``
    A ``str``. The text of the documents that a successful ``search_context`` call retrieved,
    without any instruction. A citation counts only when its quote is in this text of a result from
    the same turn. The application's ``search_context`` tool writes this key. Commons does not
    write it, because Commons ends the value of the result with an instruction to the model. The
    server does not read the value of the result, so a quote of that instruction cannot verify a
    citation. A result without this key is not evidence.
``commons_verified_results``
    A ``list`` of mappings, each with a ``quote`` and a ``source`` (both ``str``). The facts that a
    successful ``call_measure`` call computed. The result must also carry ``commons_tag`` ``"A"``.
    The measure writes this key in the ``extra`` of the ``ContentToolResult`` that it returns, and
    Commons keeps it. The server lists a fact in the reply only when its quote is a whole
    paragraph of the reply text.

For example, an application wraps ``search_context`` to write its key:

```python
def search_context(query: str) -> ContentToolResult:
    result = commons_search_context(query=query)
    if result.error is None:
        result.extra = {**(result.extra or {}), "commons_context_text": retrieved_text(result)}
    return result
```

Tracing
-------
The server does not install an OpenTelemetry tracer provider. The application owns that choice,
and a process can set a provider only once. `create_app` logs one warning when the process has
no real provider, or when the ``opentelemetry`` package is not installed. In both cases the app
still starts, and spans are not exported. To export spans, install ``opentelemetry-sdk`` and an
exporter, and set a provider before you call `create_app`. Connect gives content an OTLP
endpoint in ``OTEL_EXPORTER_OTLP_ENDPOINT`` when you turn on OpenTelemetry for the content item:

```python
import os

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

if os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
    provider = TracerProvider()
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
```

Trust model
-----------
The server trusts the ``Posit-Connect-User-Session-Token`` header. Connect deletes the header that
a client sends. Then Connect adds its own token for each viewer that it confirms, by API key or by
cookie. A viewer that Connect does not confirm gets no token, and the server answers that request
with HTTP 401. The server has no shared anonymous session.

The token is a JWT signed with HS256 and a secret that each Connect worker holds. The server
cannot check the signature and does not try. It reads the ``sub`` claim. So the app must be
reachable only through the Connect proxy. A client that can reach the app directly can send any
token.

Notes
-----
The APIs in this module are provided as a convenience and are subject to breaking changes.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from collections import OrderedDict
from collections.abc import (
    AsyncIterable,
    AsyncIterator,
    Awaitable,
    Callable,
    Iterator,
    Mapping,
    Sequence,
)
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from urllib.parse import urlsplit

from typing_extensions import TYPE_CHECKING, Any, Literal, NamedTuple, Protocol

from ._a2a_request import A2ARequest, _request_scope, current_request, visitor_guid_from_token

try:
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse
except ImportError as e:
    raise ImportError(
        "The 'fastapi' package is required to use this module. "
        "Install it with: pip install 'posit-sdk[a2a]'"
    ) from e

try:
    from a2a.auth.user import User
    from a2a.helpers.proto_helpers import new_text_message
    from a2a.server.agent_execution import AgentExecutor
    from a2a.server.request_handlers import DefaultRequestHandler
    from a2a.server.routes import (
        DefaultServerCallContextBuilder,
        ServerCallContextBuilder,
        add_a2a_routes_to_fastapi,
        create_agent_card_routes,
        create_jsonrpc_routes,
    )
    from a2a.server.tasks.inmemory_task_store import InMemoryTaskStore
    from a2a.server.tasks.task_store import TaskStore
    from a2a.types import (
        AgentCapabilities,
        AgentCard,
        AgentInterface,
        AgentProvider,
        AgentSkill,
        APIKeySecurityScheme,
        Part,
        SecurityRequirement,
        SecurityScheme,
        StringList,
        Task,
        TaskState,
        TaskStatus,
    )
    from a2a.utils.constants import PROTOCOL_VERSION_1_0
    from a2a.utils.errors import UnsupportedOperationError
except ImportError as e:
    raise ImportError(
        "The 'a2a-sdk' package is required to use this module. "
        "Install it with: pip install 'posit-sdk[a2a]'"
    ) from e

if TYPE_CHECKING:
    from a2a.server.agent_execution import RequestContext
    from a2a.server.context import ServerCallContext
    from a2a.server.events.event_queue import EventQueue
    from a2a.types import ListTasksRequest, ListTasksResponse, Message
    from starlette.types import ASGIApp, Receive, Scope, Send

__all__ = [
    "A2ARequest",
    "Agent",
    "AgentFactory",
    "AgentSkill",
    "Turn",
    "create_app",
    "current_request",
]

logger = logging.getLogger(__name__)

_JSONRPC_PATH = "/a2a/jsonrpc"
_CARD_PATH = "/.well-known/agent-card.json"
_SESSION_TOKEN_HEADER = "posit-connect-user-session-token"
_BASE_URL_HEADER = "rstudio-connect-app-base-url"
_ALLOWED_HEADERS = frozenset(
    {
        _SESSION_TOKEN_HEADER,
        "rstudio-connect-credentials",
        _BASE_URL_HEADER,
        "a2a-version",
        "user-agent",
        "accept-language",
    }
)
_MAX_STORED_TASKS = 1000
_FAILURE_TEXT = "The agent could not answer this request. Try again later."
_TOKEN_REQUIRED_TEXT = (
    "A Posit-Connect-User-Session-Token header that names a visitor is required."
)
_CARD_API_KEY_SCHEME = "connectApiKey"
# The key under which the middleware leaves the visitor on the ASGI scope.
_VISITOR_SCOPE_KEY = "posit.connect.a2a.visitor_guid"
_CURRENT_REQUEST: ContextVar[Request | None] = ContextVar(
    "commons_a2a_current_request", default=None
)

# The keys of a tool result's ``extra`` mapping that this server reads. The module docstring
# documents each one. Commons writes ``commons_tag`` (``commons._provenance``). It is not public
# API, so a renamed key or value labels every answer Untrusted, and the failure is closed. The
# application's own tools write the other two keys.
_TAG_KEY = "commons_tag"
_CONTEXT_TEXT_KEY = "commons_context_text"
_VERIFIED_RESULTS_KEY = "commons_verified_results"
_TRUSTED_TAG = "A"
# Commons labels an answer with this tag Cited only when its citation verifies. Commons keeps the
# verdict inside its citation scanner, so this server checks each citation itself. See
# `_verified_citations`.
_CITATION_TAG = "B"
# Only the output of this tool counts as retrieved context. A quote from any other tool, such as
# code output that the model wrote, cannot verify a citation.
_RETRIEVAL_TOOL = "search_context"
# Only a successful, trusted result of this tool can list verified results.
_MEASURE_TOOL = "call_measure"
_CITATION_TITLE = '<span class="commons-citation-title">'
_CITATION_QUOTE = re.compile(r"^> ?")
# Markdown emphasis and code spans of at most 300 characters. A lone ``*`` or ``_`` stays. The
# limit keeps the match linear in the length of the text, which the model writes.
_EMPHASIS = re.compile(r"(?<!\w)(`+|\*{1,3}|_{1,3})(?=\S)(.{1,300}?)(?<=\S)\1(?!\w)", re.DOTALL)
_WHITESPACE = re.compile(r"\s+")
# The folds that Commons applies to a quote and its source before it compares them.
_FOLDS = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"})
_MIN_QUOTE_LENGTH = 10
_CITATION_SOURCE = "Retrieved Commons context"

# The rules of the caller that reads a reply (Posit Assistant) for each citation and verified
# result. They come from `tool-provenance.ts` in that project, and `_caller_accepts` holds them.
# The caller keeps at most 8 entries of each kind. The server sends no entry that the caller would
# drop, so the size of the metadata has a fixed bound.
_MAX_EVIDENCE = 8
_MAX_QUOTE_UNITS = 600
_MAX_SOURCE_UNITS = 200
_CALLER_BANNED = re.compile(r"[\r\n<>]")
# The characters that JavaScript ``String.prototype.trim`` removes. Python ``str.strip`` removes
# a different set, such as ``\x1c``, and keeps ``\ufeff``.
_JS_WHITESPACE = (
    "\t\n\x0b\x0c\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009"
    "\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
)

# The caller cuts the text of a reply at 20,000 characters, and refuses a reply of more than 1 MiB.
_DEFAULT_MAX_REPLY_CHARS = 20_000
_TRUNCATION_NOTICE = "[The server cut this reply because it was too long.]"
# The server writes every paragraph break as this separator, and the notice is its own paragraph.
_PARAGRAPH_SEPARATOR = "\n\n"
_TRUNCATION_CUT = _PARAGRAPH_SEPARATOR + _TRUNCATION_NOTICE
# A line break followed by blank lines. The caller splits the text of a reply into paragraphs at
# each blank line, and the server collapses a run of them into one separator.
_PARAGRAPH_BREAK = re.compile(r"\r?\n(?:[ \t]*\r?\n)+")

_TRUSTED = "Trusted"
_CITED = "Cited"
_UNTRUSTED = "Untrusted"
# The body text of each badge, as Commons writes it. The server builds every badge from this table,
# so no badge in the answer text is ever forwarded.
_BADGES = {
    _TRUSTED: "This answer comes from a trusted calculation.",
    _CITED: "This answer cites context from a trusted source that supports its approach.",
    _UNTRUSTED: (
        "This answer was not produced by a trusted calculation and does not cite trusted context."
    ),
}
_BADGE_INFO = '<commons-provenance-info class="commons-provenance-info"></commons-provenance-info>'
# Matched without regard to case, so that an upper-case tag cannot pass through as answer text.
_ASIDE_OPEN = re.compile(r"<shiny-aside", re.IGNORECASE)
_ASIDE_CLOSE = re.compile(r"</shiny-aside>", re.IGNORECASE)
# The tags that Commons writes. Each one appears only inside an aside, so a stray one is removed.
_COMMONS_TAGS = re.compile(
    r"</?(?:span|blockquote|commons-provenance-info)\b[^<>]*>", re.IGNORECASE
)


class Turn(Protocol):
    """One turn of a conversation.

    The server reads the label of an answer from the tool results in the turns that the answer's
    message added. A content is a tool result when it has an ``extra`` mapping. The server reads
    these fields of a tool result, and it does not assume that they exist:

    ``extra``
        A mapping of the keys that tools write. See "Tool results" in the module documentation.
    ``request.name``
        The name of the tool that the model called, such as ``search_context``.
    ``error``
        The error of a failed call, or None. The server ignores a result that has an error.

    An agent whose turns do not match gets the label Untrusted, and the server logs why at debug
    level.
    """

    @property
    def contents(self) -> Sequence[object]:
        """The contents of the turn: text, tool requests and tool results.

        The type is wide because a turn mixes kinds of content, and only tool results matter.
        """
        ...


class Agent(Protocol):
    """The part of a Commons agent that the A2A server uses.

    ``stream_async`` returns an async iterable of chunks. Only ``str`` chunks are kept. Other
    chunks are skipped. ``get_turns`` returns the conversation's turns, including the tool results
    of each turn. The server reads each answer's label from the turns that its message added.
    """

    async def stream_async(self, text: str, *, content: Literal["text"]) -> AsyncIterable[Any]:
        """Answer a question and return the answer as a stream of chunks."""
        ...

    def get_turns(self) -> Sequence[Turn]:
        """Return the conversation's turns, in order."""
        ...


AgentFactory = Callable[[A2ARequest], Agent]
"""Builds the agent for a conversation.

The server calls it synchronously, on the event loop. It runs for the first message of a
conversation, and again after the conversation's agent is evicted or its turn fails.
"""


def create_app(
    agent_factory: AgentFactory,
    *,
    name: str,
    description: str,
    skills: Sequence[AgentSkill],
    version: str = "0.1.0",
    max_contexts: int = 100,
    max_reply_chars: int = _DEFAULT_MAX_REPLY_CHARS,
) -> FastAPI:
    """Create a FastAPI application that serves agents over A2A.

    The agent card's public URLs are computed for each request, in this order:

    1. The ``RStudio-Connect-App-Base-URL`` header. Connect appends its own value after any value
       that the client sent, so the last value is used. It must be an ``http`` or ``https`` URL.
    2. ``CONNECT_SERVER`` and ``CONNECT_CONTENT_GUID``, joined as ``<server>/content/<guid>``.
    3. The base URL of the request.

    Trailing slashes are removed from the base URL. The card's provider URL is
    ``CONNECT_SERVER`` when it is set, and the base URL otherwise.

    The application does not check API keys. Connect authenticates the request before it reaches
    the content, and Connect removes the ``Authorization`` header.

    Every request except the agent card must send a ``Posit-Connect-User-Session-Token`` header
    that names a visitor. A request without the header, or with a token that names no visitor, gets
    HTTP 401 before any agent runs. A request that carries more than one such header also gets HTTP
    401. The agent card is served without the header, for ``GET`` and ``HEAD`` requests. Agents and
    tasks are keyed by visitor, so without this check a client could share a conversation with
    another client by choosing its A2A context ID.

    A message with several text parts is one prompt. The parts are joined with newlines.

    The label of an answer comes from the tool results of its turn, never from its text. See
    "Tool results" in the module documentation for the keys that the server reads.

    - A turn whose data tool ran and tagged its result as trusted is labelled Trusted.
    - A turn whose tool tagged its result as citing context is labelled Cited when every citation
      in the answer quotes a document that a ``search_context`` call returned in the same turn.
      Otherwise it is labelled Untrusted. A citation in an answer whose turn has no such tag does
      not make it Cited, even when a ``search_context`` call returned the quote. Cited needs a ``search_context`` match. A quote of a measure definition or
      a dictionary is labelled Untrusted, because the server checks only ``search_context`` results.
    - Any other turn is labelled Untrusted. This includes a clarifying question and a turn whose
      tool failed.

    Citation asides in the answer are checked against the retrieved documents. Other asides never
    set the label. The server removes every aside from the text. It replaces each verified citation
    with a paragraph that holds the quote, in the wording of the source.

    The reply has a second part after its text. The part is the badge for the reply's label: HTML
    with media type ``text/html``, and metadata that sets ``commons.kind`` to
    ``provenance-badge``. The server builds the badge from its own table, so the badge has no icon
    and no external URL.

    The metadata of the reply has the label in ``commons.provenance``. It can also have
    ``commons.citations`` and ``commons.verifiedResults``, each a list of at most 8 entries with a
    ``quote`` and a ``source``. An entry stays only when its quote is a whole paragraph of the reply
    text. The paragraph rule is the one that Posit Assistant uses: the text is split at each blank
    line, and each paragraph is trimmed. Posit Assistant also drops an entry that breaks its own
    rules, so the server does not send one. A quote has 1 to 600 UTF-16 code units, and a source
    has 1 to 200. A quote has no white space at its ends. A source is not blank. Neither has a
    line break, ``<``, or ``>``. With these limits the metadata cannot make a reply larger than
    1 MiB, which Posit Assistant refuses, as long as ``max_reply_chars`` is at most 20,000.

    The text of a reply has at most ``max_reply_chars`` characters, with the cut notice. A longer
    text is cut at the last paragraph break that leaves room for the notice. The notice is its own
    paragraph. If not even the first paragraph fits, the cut is hard, in the middle of a paragraph.
    Citations and verified results that the cut removed are not listed, and a part of a paragraph
    that a hard cut leaves never counts as a quote. The label and the badge part are not in the
    text, so a cut does not change them.

    A turn that fails is stored as a failed task. The task is visible only to the visitor who sent
    the message. The store keeps the most recent 1000 saved tasks and deletes older ones.

    Parameters
    ----------
    agent_factory
        Builds the agent for a conversation. A conversation is one visitor and one A2A context. The
        factory runs on the first message of each conversation. The server keeps that agent for
        later messages, so the factory does not see later messages' session tokens. A tool that
        needs the visitor's credentials calls `current_request` at call time. The factory must
        return quickly, because it runs on the event loop. The agent must implement
        ``stream_async`` and ``get_turns``.
    name
        The agent's name, shown in the agent card and the API docs.
    description
        The agent's description.
    skills
        The skills that the agent card lists. Build each one with `AgentSkill`, which this module
        re-exports from ``a2a-sdk``.
    version
        The agent's version.
    max_contexts
        The number of conversations that keep an agent in memory. When a new conversation needs a
        slot, the least recently used conversation with no message in flight loses its agent, and
        its next message starts a new conversation. A conversation with a message in flight or
        queued is not evicted, so the limit can be exceeded while every other conversation is busy.
        A conversation whose turn fails also loses its agent.
    max_reply_chars
        The most characters in the text of a reply. The default is 20,000, which is the limit of
        Posit Assistant. The limit counts Unicode code points and includes the cut notice. A longer
        reply is cut as the "Reply size" section says. A value above 20,000 does not help a reader
        that applies its own limit, and a reply of more than 1 MiB is refused by Posit Assistant.

    Returns
    -------
    FastAPI
        The application. It serves the agent card at ``/.well-known/agent-card.json`` and the
        JSON-RPC endpoint at ``/a2a/jsonrpc``.

    Raises
    ------
    ValueError
        If ``max_contexts`` is less than 1, or if ``max_reply_chars`` is too small to hold the cut
        notice and one character of text.
    """
    if max_contexts < 1:
        raise ValueError("max_contexts must be at least 1.")
    if max_reply_chars <= len(_TRUNCATION_CUT):
        raise ValueError(
            f"max_reply_chars must be more than {len(_TRUNCATION_CUT)}, "
            "so that a cut reply holds its notice and some text."
        )
    _warn_when_spans_are_not_exported()
    template = _build_card(name, description, version, skills, base_url="")
    handler = DefaultRequestHandler(
        agent_executor=_CommonsExecutor(_Sessions(agent_factory, max_contexts), max_reply_chars),
        task_store=_BoundedTaskStore(_MAX_STORED_TASKS),
        agent_card=template,
    )
    app = FastAPI(title=name, description=description, version=version)
    app.add_middleware(_RequestCapture)
    app.add_middleware(_RequireSessionToken)
    add_a2a_routes_to_fastapi(
        app,
        agent_card_routes=create_agent_card_routes(
            template,
            card_modifier=_localized_card(name, description, version, skills),
        ),
        jsonrpc_routes=create_jsonrpc_routes(
            handler,
            rpc_url=_JSONRPC_PATH,
            context_builder=_VisitorContextBuilder(),
        ),
    )
    return app


def _warn_when_spans_are_not_exported() -> None:
    """Log one warning when the process has no real OpenTelemetry tracer provider.

    The server never installs a provider. The application owns that choice, and OpenTelemetry
    allows one provider for each process. A missing ``opentelemetry`` package is not an error,
    because spans are optional.
    """
    try:
        from opentelemetry import trace
    except ImportError:
        logger.warning(
            "opentelemetry is not installed, so spans are not exported. "
            "Install opentelemetry-sdk and an exporter to export them."
        )
        return
    if isinstance(
        trace.get_tracer_provider(), (trace.ProxyTracerProvider, trace.NoOpTracerProvider)
    ):
        logger.warning(
            "No OpenTelemetry tracer provider is set, so spans are not exported. "
            "Set a tracer provider before you call create_app."
        )


def _localized_card(
    name: str,
    description: str,
    version: str,
    skills: Sequence[AgentSkill],
) -> Callable[[AgentCard], Awaitable[AgentCard]]:
    async def modify(_: AgentCard) -> AgentCard:
        request = _CURRENT_REQUEST.get()
        base_url = "" if request is None else _public_base_url(request)
        return _build_card(name, description, version, skills, base_url)

    return modify


def _build_card(
    name: str,
    description: str,
    version: str,
    skills: Sequence[AgentSkill],
    base_url: str,
) -> AgentCard:
    api_key = APIKeySecurityScheme(
        location="header",
        name="Authorization",
        description="Posit Connect API key, sent as `Key <api-key>`.",
    )
    card = AgentCard(
        name=name,
        description=description,
        version=version,
        skills=list(skills),
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        capabilities=AgentCapabilities(streaming=False),
        supported_interfaces=[
            AgentInterface(
                url=f"{base_url}{_JSONRPC_PATH}",
                protocol_binding="JSONRPC",
                protocol_version=PROTOCOL_VERSION_1_0,
            )
        ],
        security_schemes={_CARD_API_KEY_SCHEME: SecurityScheme(api_key_security_scheme=api_key)},
        security_requirements=[
            SecurityRequirement(schemes={_CARD_API_KEY_SCHEME: StringList(list=[])})
        ],
    )
    provider_url = _connect_server() or base_url
    if provider_url:
        card.provider.CopyFrom(AgentProvider(organization="Posit Connect", url=provider_url))
    return card


def _connect_server() -> str:
    return os.environ.get("CONNECT_SERVER", "").rstrip("/")


def _public_base_url(request: Request) -> str:
    forwarded = _forwarded_base_url(request)
    if forwarded is not None:
        return forwarded
    guid = os.environ.get("CONNECT_CONTENT_GUID", "")
    server = _connect_server()
    if server and guid:
        return f"{server}/content/{guid}"
    return str(request.base_url).rstrip("/")


def _forwarded_base_url(request: Request) -> str | None:
    # Connect appends its own value of this header after any value the client sent, so the last
    # value is Connect's. A client can send earlier values, so only the last one is used. Unlike
    # the session token, which Connect overwrites, this header keeps client values.
    values = request.headers.getlist(_BASE_URL_HEADER)
    if not values:
        return None
    candidate = values[-1].strip().rstrip("/")
    parts = urlsplit(candidate)
    if parts.scheme in ("http", "https") and parts.netloc:
        return candidate
    return None


class _RequestCapture:
    """Record each HTTP request so that the card modifier can read its headers and URL."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        token = _CURRENT_REQUEST.set(Request(scope))
        try:
            await self.app(scope, receive, send)
        finally:
            _CURRENT_REQUEST.reset(token)


class _RequireSessionToken:
    """Answer HTTP 401 to each request that does not name a visitor, except the agent card.

    The middleware reads the token once. It puts the visitor on the request scope under
    ``_VISITOR_SCOPE_KEY`` for the code that runs after it.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or _is_agent_card(scope):
            await self.app(scope, receive, send)
            return
        # Connect overwrites this header with its own value, so a request that carries two values
        # did not come through Connect as a whole. The request is refused, and no value is read.
        values = Request(scope).headers.getlist(_SESSION_TOKEN_HEADER)
        visitor = visitor_guid_from_token(values[0] if len(values) == 1 else None)
        if visitor is None:
            response = JSONResponse({"error": _TOKEN_REQUIRED_TEXT}, status_code=401)
            await response(scope, receive, send)
            return
        scope[_VISITOR_SCOPE_KEY] = visitor
        await self.app(scope, receive, send)


def _is_agent_card(scope: Scope) -> bool:
    return scope["method"] in ("GET", "HEAD") and _route_path(scope) == _CARD_PATH


def _route_path(scope: Scope) -> str:
    """Return the request path below the root path of the app, as the Starlette router reads it.

    The comparison with the card path is exact, so a path that only ends like it, such as
    ``/x/.well-known/agent-card.json``, is not the agent card.
    """
    path, root_path = scope["path"], scope.get("root_path", "")
    if not root_path or not path.startswith(root_path):
        return path
    rest = path[len(root_path) :]
    return rest if rest == "" or rest.startswith("/") else path


class _VisitorUser(User):
    """The visitor named by the session token. The SDK scopes tasks by ``user_name``."""

    def __init__(self, visitor_guid: str) -> None:
        self._visitor_guid = visitor_guid

    @property
    def is_authenticated(self) -> bool:
        # The middleware refuses every request that names no visitor.
        return True

    @property
    def user_name(self) -> str:
        return self._visitor_guid


class _VisitorContextBuilder(ServerCallContextBuilder):
    """Builds call contexts whose user is the visitor, so that tasks are scoped to the visitor."""

    def __init__(self) -> None:
        self._default = DefaultServerCallContextBuilder()

    def build(self, request: Request) -> ServerCallContext:
        context = self._default.build(request)
        context.user = _VisitorUser(request.scope[_VISITOR_SCOPE_KEY])
        return context


class _BoundedTaskStore(TaskStore):
    """In-memory tasks, scoped by owner, that keeps the most recently saved ``limit`` tasks.

    The store records the call context of each saved task, so an evicted task is deleted under the
    owner that saved it.
    """

    def __init__(self, limit: int) -> None:
        self._store = InMemoryTaskStore()
        self._limit = limit
        self._saved: OrderedDict[tuple[str, str], ServerCallContext] = OrderedDict()

    async def save(self, task: Task, context: ServerCallContext) -> None:
        await self._store.save(task, context)
        key = (context.user.user_name, task.id)
        self._saved[key] = context
        self._saved.move_to_end(key)
        while len(self._saved) > self._limit:
            (_, task_id), evicted = self._saved.popitem(last=False)
            await self._store.delete(task_id, evicted)

    async def get(self, task_id: str, context: ServerCallContext) -> Task | None:
        return await self._store.get(task_id, context)

    async def list(
        self, params: ListTasksRequest, context: ServerCallContext
    ) -> ListTasksResponse:
        return await self._store.list(params, context)

    async def delete(self, task_id: str, context: ServerCallContext) -> None:
        await self._store.delete(task_id, context)
        self._saved.pop((context.user.user_name, task_id), None)


@dataclass
class _Session:
    agent: Agent
    lock: asyncio.Lock
    # Messages that are queued on the lock or running. A session with a count above zero is kept.
    in_flight: int = 0
    # Set when a turn ends in an error or a cancellation. The agent is rebuilt before the next turn.
    stale: bool = False


_SessionKey = tuple[str, str]


def _session_key(request: A2ARequest) -> _SessionKey:
    return (request.visitor_guid, request.context_id)


class _Sessions:
    """Agents for conversations, keyed by visitor and A2A context.

    The key includes the visitor, so a context ID that another visitor sends never reaches
    the first visitor's agent.
    """

    def __init__(self, factory: AgentFactory, max_contexts: int) -> None:
        self._factory = factory
        self._max_contexts = max_contexts
        self._sessions: OrderedDict[_SessionKey, _Session] = OrderedDict()

    def session_for(self, request: A2ARequest) -> _Session:
        """Return the conversation's session, creating it with the factory when it is new."""
        key = _session_key(request)
        session = self._sessions.get(key)
        if session is None:
            session = _Session(agent=self._factory(request), lock=asyncio.Lock())
            self._sessions[key] = session
            self._evict_idle(keep=key)
        self._sessions.move_to_end(key)
        return session

    @asynccontextmanager
    async def turn(self, request: A2ARequest) -> AsyncIterator[Agent]:
        """Yield the conversation's agent after the messages before it in the conversation finish.

        A turn that ends in an error or a cancellation marks the session stale. The next turn that
        gets the lock builds a new agent before it runs, so one key never has two agents running.
        The session counts as in flight from the moment the message arrives until its turn ends.
        Eviction cannot remove a session with a message queued behind another message.
        """
        session = self.session_for(request)
        session.in_flight += 1
        try:
            async with session.lock:
                if session.stale:
                    session.agent = self._factory(request)
                    session.stale = False
                try:
                    yield session.agent
                except BaseException:
                    session.stale = True
                    raise
        finally:
            session.in_flight -= 1

    def _evict_idle(self, keep: _SessionKey) -> None:
        """Evict least recently used sessions with no message in flight until the limit holds."""
        while len(self._sessions) > self._max_contexts:
            victim = next(
                (
                    key
                    for key, session in self._sessions.items()
                    if key != keep and session.in_flight == 0
                ),
                None,
            )
            if victim is None:
                return
            del self._sessions[victim]


class _Evidence(NamedTuple):
    """One citation or verified result: the quote and the name of its source."""

    quote: str
    source: str


class _Answer(NamedTuple):
    """One agent answer: its visible text, the label of its turn, and its evidence.

    The evidence is a set of candidates. `_fit_answer` keeps those that the final text supports.
    """

    text: str
    provenance: str
    citations: tuple[_Evidence, ...] = ()
    verified_results: tuple[_Evidence, ...] = ()


class _CommonsExecutor(AgentExecutor):
    """Answers each A2A message with one agent message, or one failed task."""

    def __init__(self, sessions: _Sessions, max_reply_chars: int) -> None:
        self._sessions = sessions
        self._max_reply_chars = max_reply_chars

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        # The SDK sets the context ID of every SendMessage request, generating one if needed.
        assert context.context_id is not None
        context_id = context.context_id
        request = _a2a_request(context, context_id)
        try:
            answer = await self._answer(context, request)
            reply = _reply(_fit_answer(answer, self._max_reply_chars), context_id)
        except Exception:
            logger.exception("The agent failed in A2A context %r.", context_id)
            await event_queue.enqueue_event(_failed_task(context, context_id))
            return
        await event_queue.enqueue_event(reply)

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:  # noqa: ARG002
        raise UnsupportedOperationError()

    async def _answer(self, context: RequestContext, request: A2ARequest) -> _Answer:
        with _request_scope(request):
            async with self._sessions.turn(request) as agent:
                before = len(agent.get_turns())
                stream = await agent.stream_async(context.get_user_input(), content="text")
                chunks = [chunk async for chunk in stream]
                exchange = agent.get_turns()[before:]
        raw = "".join(chunk for chunk in chunks if isinstance(chunk, str))
        return _assemble_answer(raw, exchange)


def _a2a_request(context: RequestContext, context_id: str) -> A2ARequest:
    state_headers = context.call_context.state.get("headers", {})
    headers = {name: value for name, value in state_headers.items() if name in _ALLOWED_HEADERS}
    return A2ARequest(
        context_id=context_id,
        # The middleware refused every request without a token that names a visitor.
        user_session_token=headers[_SESSION_TOKEN_HEADER],
        visitor_guid=context.call_context.user.user_name,
        headers=headers,
    )


def _reply(answer: _Answer, context_id: str) -> Message:
    message = new_text_message(answer.text, context_id=context_id)
    commons: dict[str, Any] = {"provenance": answer.provenance}
    if answer.verified_results:
        commons["verifiedResults"] = _evidence_json(answer.verified_results)
    if answer.citations:
        commons["citations"] = _evidence_json(answer.citations)
    message.metadata.update({"commons": commons})
    badge_part = Part(text=_badge_html(answer.provenance), media_type="text/html")
    badge_part.metadata.update({"commons": {"kind": "provenance-badge"}})
    message.parts.append(badge_part)
    return message


def _evidence_json(evidence: Sequence[_Evidence]) -> list[dict[str, str]]:
    return [{"quote": item.quote, "source": item.source} for item in evidence]


def _failed_task(context: RequestContext, context_id: str) -> Task:
    status_message = new_text_message(
        _FAILURE_TEXT, context_id=context_id, task_id=context.task_id
    )
    return Task(
        id=context.task_id,
        context_id=context_id,
        status=TaskStatus(state=TaskState.TASK_STATE_FAILED, message=status_message),
    )


def _fit_answer(answer: _Answer, max_chars: int) -> _Answer:
    """Return the answer as the server sends it: text of at most ``max_chars`` and its evidence.

    This is the only place that cuts a text and decides which evidence stays. The caller of the
    server keeps a citation or a verified result only when its quote is a whole paragraph of the
    text it reads, so an entry stays only when its quote is a whole paragraph that the cut kept.
    """
    cut = _cut_to_limit(answer.text, max_chars)
    return answer._replace(
        text=cut.text,
        citations=_supported(answer.citations, cut.whole_paragraphs),
        verified_results=_supported(answer.verified_results, cut.whole_paragraphs),
    )


class _CutText(NamedTuple):
    """A text within the limit, and the paragraphs of it that the cut left whole."""

    text: str
    whole_paragraphs: set[str]


def _cut_to_limit(text: str, limit: int) -> _CutText:
    """Cut the text to ``limit`` characters, and say which paragraphs of the result are whole.

    A text within the limit is unchanged, and all of its paragraphs are whole. A longer text is
    cut at the last paragraph break that leaves room for the notice, and the notice is its own
    paragraph. The notice is never a whole paragraph of the answer. When not even the first
    paragraph fits, the cut is hard, in the middle of a paragraph, and no paragraph is whole.
    The part that a hard cut leaves must never match a shorter quote.
    """
    if len(text) <= limit:
        return _CutText(text, _whole_paragraphs(text))
    room = limit - len(_TRUNCATION_CUT)
    whole_end = 0
    for paragraph_break in _PARAGRAPH_BREAK.finditer(text):
        end = paragraph_break.start()
        while end > 0 and text[end - 1] in _JS_WHITESPACE:
            end -= 1
        if end > room:
            break
        whole_end = end
    if whole_end == 0:
        return _CutText(text[:room].rstrip(_JS_WHITESPACE) + _TRUNCATION_CUT, set())
    return _CutText(text[:whole_end] + _TRUNCATION_CUT, _whole_paragraphs(text[:whole_end]))


def _whole_paragraphs(text: str) -> set[str]:
    """Return the non-empty paragraphs of a text, split and trimmed as the caller reads them."""
    paragraphs = (_js_trim(paragraph) for paragraph in _PARAGRAPH_BREAK.split(text))
    return {paragraph for paragraph in paragraphs if paragraph}


def _supported(candidates: Sequence[_Evidence], paragraphs: set[str]) -> tuple[_Evidence, ...]:
    """Return the first distinct candidates that the caller accepts and that quote a paragraph.

    The filter runs before the cap, so a candidate that the caller would drop never uses a place.
    """
    supported = {
        item: None for item in candidates if item.quote in paragraphs and _caller_accepts(item)
    }
    return tuple(supported)[:_MAX_EVIDENCE]


def _caller_accepts(item: _Evidence) -> bool:
    """Return whether the caller keeps an entry. This is the caller's rule for one entry.

    A quote has 1 to 600 UTF-16 code units, which is what JavaScript counts, and has no leading or
    trailing white space. A source has 1 to 200 units and is not blank. Neither has a carriage
    return, a line feed, ``<``, or ``>``. The caller also needs a quote of at least one unit. No
    check is here for that, because a quote must be a paragraph, and no paragraph is empty.
    """
    return (
        _utf16_units(item.quote) <= _MAX_QUOTE_UNITS
        and _js_trim(item.quote) == item.quote
        and _utf16_units(item.source) <= _MAX_SOURCE_UNITS
        and _js_trim(item.source) != ""
        and not _CALLER_BANNED.search(item.quote + item.source)
    )


def _utf16_units(text: str) -> int:
    return len(text.encode("utf-16-le", errors="surrogatepass")) // 2


def _js_trim(text: str) -> str:
    return text.strip(_JS_WHITESPACE)


def _verified_candidates(results: Sequence[_ToolOutput]) -> tuple[_Evidence, ...]:
    """Return the facts that the trusted measure calls of the exchange list.

    Only a ``call_measure`` result that carries the trusted tag counts. An item that is not a
    mapping with a string ``quote`` and a string ``source`` is skipped.
    """
    found: list[_Evidence] = []
    for result in results:
        if result.tool != _MEASURE_TOOL or result.extra.get(_TAG_KEY) != _TRUSTED_TAG:
            continue
        listed = result.extra.get(_VERIFIED_RESULTS_KEY)
        if not isinstance(listed, list):
            continue
        for item in listed:
            if not isinstance(item, dict):
                continue
            quote, source = item.get("quote"), item.get("source")
            if isinstance(quote, str) and isinstance(source, str):
                found.append(_Evidence(quote, source))
    return tuple(found)


_CitationSpan = tuple[int, int, str]


def _assemble_answer(raw: str, exchange: Sequence[Turn]) -> _Answer:
    """Build the answer of one exchange from the model's text and the turns that it added.

    The label comes from the tool results of the exchange, never from the text. The text matters
    only through its citations, and those are checked against the documents that the exchange
    retrieved.
    """
    results = _tool_results(exchange)
    tags = _tool_tags(results)
    citations = _verified_citations(results, raw) if _CITATION_TAG in tags else []
    return _Answer(
        text=_visible_text(raw, citations),
        provenance=_provenance_label(tags, citations),
        citations=tuple(_Evidence(quote, _CITATION_SOURCE) for _, _, quote in citations),
        verified_results=_verified_candidates(results),
    )


def _provenance_label(tags: set[str], citations: Sequence[_CitationSpan]) -> str:
    """Return the label for the tags of an exchange and its verified citations.

    A B tag makes the answer Cited when it has verified citations, and Untrusted otherwise. It
    does so even when an A tag is present. An A tag alone makes the answer Trusted.
    """
    if _CITATION_TAG in tags:
        return _CITED if citations else _UNTRUSTED
    return _TRUSTED if _TRUSTED_TAG in tags else _UNTRUSTED


def _verified_citations(results: Sequence[_ToolOutput], raw: str) -> list[_CitationSpan]:
    """Return the citations in the answer, each with the wording of its source.

    Each citation is a start position, an end position, and the matched wording. The list is
    empty when the answer has no citation, and when any one citation does not quote a document
    that a ``search_context`` call returned in the exchange. So one bad citation fails them all.
    """
    documents = _retrieved_texts(results)
    matches: list[_CitationSpan] = []
    for start, end, quote in _citation_spans(raw):
        matched = _matched_source(quote, documents)
        if matched is None:
            return []
        matches.append((start, end, matched))
    return matches


def _citation_spans(raw: str) -> list[tuple[int, int, str | None]]:
    """Return citation locations and quotes. A malformed citation has the quote None."""
    return [
        (start, end, _quote_of(body))
        for start, end in _asides(raw)
        if (body := _aside_body(raw[start:end])).startswith(_CITATION_TITLE)
    ]


def _aside_body(aside: str) -> str:
    """Return the text of an aside after its opening tag, without its closing tag."""
    return _ASIDE_CLOSE.sub("", aside[aside.find(">") + 1 :])


def _quote_of(body: str) -> str | None:
    """Return the quote in a citation body, or None unless it holds exactly one blockquote run."""
    lines = body.split("\n")
    quoted = [line.startswith(">") for line in lines]
    runs = sum(
        1 for index, flag in enumerate(quoted) if flag and (index == 0 or not quoted[index - 1])
    )
    if runs != 1:
        return None
    kept = [line for line, flag in zip(lines, quoted, strict=True) if flag]
    return "\n".join(_CITATION_QUOTE.sub("", line) for line in kept)


def _retrieved_texts(results: Sequence[_ToolOutput]) -> list[str]:
    """Return the cleaned text of each retrieval call in the exchange.

    The text is the ``commons_context_text`` of the result. The result's own value is not used,
    because Commons ends it with an instruction to the model, which is not retrieved context.
    A result without the key, or with a value that is not a string, is no evidence.
    """
    texts: list[str] = []
    for result in results:
        document = result.extra.get(_CONTEXT_TEXT_KEY) if result.tool == _RETRIEVAL_TOOL else None
        if isinstance(document, str):
            texts.append(_clean(document))
    return texts


def _matched_source(quote: str | None, documents: Sequence[str]) -> str | None:
    """Return the wording of the first document that holds the quote, or None.

    Commons folds quotes and dashes before it compares a quote with its source, so the match
    folds them too. The result is the source's wording, not the model's.
    """
    if quote is None:
        return None
    needle = _clean(quote).translate(_FOLDS)
    if len(needle) < _MIN_QUOTE_LENGTH:
        return None
    for document in documents:
        offset = document.translate(_FOLDS).find(needle)
        if offset >= 0:
            return document[offset : offset + len(needle)]
    return None


def _clean(text: str) -> str:
    """Remove emphasis marks and make each run of white space one space."""
    return _WHITESPACE.sub(" ", _EMPHASIS.sub(r"\2", text)).strip()


class _ToolOutput(NamedTuple):
    """A successful tool result: the name of its tool, and its ``extra`` mapping."""

    tool: object
    extra: Mapping[str, Any]


def _tool_results(turns: Sequence[Turn]) -> list[_ToolOutput]:
    """Return the successful tool results of the turns. Every reader of results uses this.

    A content counts when it has an ``extra`` mapping and no error. The reads are tolerant, so an
    agent whose turns do not match `Turn` gets the label Untrusted and does not fail. The debug
    log says why.
    """
    results: list[_ToolOutput] = []
    for turn in turns:
        for content in turn.contents:
            extra = getattr(content, "extra", None)
            if not isinstance(extra, Mapping) or getattr(content, "error", None) is not None:
                continue
            tool = getattr(getattr(content, "request", None), "name", None)
            results.append(_ToolOutput(tool, extra))
    if not results:
        logger.debug(
            "The exchange has no successful tool result with an extra mapping, so no tag was "
            "read and the answer is labelled Untrusted."
        )
    return results


def _tool_tags(results: Sequence[_ToolOutput]) -> set[str]:
    """Return the string tags that the tool results carry. A tag that is not a string is ignored."""
    tags = (result.extra.get(_TAG_KEY) for result in results)
    return {tag for tag in tags if isinstance(tag, str)}


def _badge_html(label: str) -> str:
    return f'<shiny-aside label="{label}">{_BADGES[label]} {_BADGE_INFO}</shiny-aside>'


def _visible_text(raw: str, citations: Sequence[_CitationSpan] = ()) -> str:
    """Return the answer's prose and its verified quotes, in order, with no model-written asides.

    Each verified citation becomes a paragraph that holds the quote of its source. Every other
    aside, and every Commons tag, is removed. Extra blank lines are collapsed.
    """
    quotes = {start: quote for start, _, quote in citations}
    kept: list[str] = []
    position = 0
    for start, end in _asides(raw):
        kept.append(_without_tags(raw[position:start]))
        if start in quotes:
            kept.extend((_PARAGRAPH_SEPARATOR, quotes[start], _PARAGRAPH_SEPARATOR))
        position = end
    kept.append(_without_tags(raw[position:]))
    return _js_trim(_PARAGRAPH_BREAK.sub(_PARAGRAPH_SEPARATOR, "".join(kept)))


def _without_tags(prose: str) -> str:
    return _COMMONS_TAGS.sub("", _ASIDE_CLOSE.sub("", prose))


def _asides(raw: str) -> Iterator[tuple[int, int]]:
    """Yield the start and end positions of each aside, in order."""
    position = 0
    while (opened := _ASIDE_OPEN.search(raw, position)) is not None:
        position = _aside_end(raw, opened.start())
        yield opened.start(), position


def _aside_end(raw: str, start: int) -> int:
    """Return the position after the aside that opens at ``start``.

    An aside ends at its closing tag, or at the next opening tag, or at the end of the text. The
    searches stop at the next opening tag, so each character is scanned once.
    """
    boundary = _ASIDE_OPEN.search(raw, start + 1)
    limit = len(raw) if boundary is None else boundary.start()
    close = _ASIDE_CLOSE.search(raw, start, limit)
    return limit if close is None else close.end()
