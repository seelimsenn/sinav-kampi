"""Client for a local Ollama server: JSON answers that follow a schema, and embeddings."""

import base64
import copy
import json
import re
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Literal

import httpx
import numpy as np

from sinavkampi.config import is_cloud_name

CONTEXT_TOKENS = 12288  # a lesson reads two slides twice and writes a long reply
EMBED_CONTEXT_TOKENS = 2048
KEEP_ALIVE = "5m"
# The first token waits for the model to load and read the prompt, so reading may take long.
TIMEOUT = httpx.Timeout(120.0, connect=3.0)
STATUS_TIMEOUT = httpx.Timeout(3.0)
# Query format and task text from the Qwen3-Embedding model card; documents get no prefix.
QUERY_PREFIX = (
    "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:"
)

Reason = Literal["not_running", "model_missing", "timeout", "bad_output", "stopped", "thin_topic"]


class ModelUnavailable(RuntimeError):
    def __init__(self, reason: Reason, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason


# A backslash that JSON would misread: one of a LaTeX command that begins like an escape (\text
# is a tab followed by "ext"), or one that is no escape at all (\sum), which loses the reply.
_LATEX = re.compile(
    r"(?<!\\)((?:\\\\)*)\\(?:(?=(?:text\w*|times|frac|tfrac|theta|tau|tilde|to|triangle\w*|bar"
    r"|beta|binom\w*|big\w*|begin|bmatrix|boxed|rho|right\w*|rangle|rceil|rfloor|forall|neq"
    r'|nabla)(?![a-zA-Z]))|(?!["\\/bfnrtu])|(?=u(?![0-9a-fA-F]{4})))'
)


def keep_latex(text: str) -> str:
    """The model's JSON with the backslash of its formulas doubled where it wrote only one."""
    return _LATEX.sub(r"\1\\\\", text)


class Ollama:
    def __init__(
        self,
        base_url: str,
        chat_model: str,
        embed_model: str,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.chat_model = chat_model
        self.embed_model = embed_model
        self._stopped = threading.Event()
        # trust_env=False: a proxy set in the environment must never see document text.
        self._http = httpx.Client(
            base_url=base_url, timeout=TIMEOUT, trust_env=False, transport=transport
        )

    def stopped_by(self, event: threading.Event) -> "Ollama":
        """The same client, but once `event` is set its answers end with "stopped"."""
        client = copy.copy(self)
        client._stopped = event
        return client

    def _local_models(self) -> list[str]:
        """Installed models, without those that Ollama would run on its own servers."""
        response = self._http.get("/api/tags", timeout=STATUS_TIMEOUT)
        response.raise_for_status()
        return [
            model["name"]
            for model in response.json()["models"]
            if not (
                model.get("remote_host")
                or model.get("remote_model")
                or is_cloud_name(model["name"])
            )
        ]

    def _require_local(self, model: str) -> None:
        """Checked before any text is sent: a local-looking name can stand for a cloud model."""
        if not _installed(model, self._local_models()):
            raise ModelUnavailable("model_missing", f"{model} is not on this computer")

    def status(self) -> dict:
        """{"running", "models", "chat_ready", "embed_ready"}; never raises."""
        try:
            names = self._local_models()
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            return {"running": False, "models": [], "chat_ready": False, "embed_ready": False}
        return {
            "running": True,
            "models": names,
            "chat_ready": _installed(self.chat_model, names),
            "embed_ready": _installed(self.embed_model, names),
        }

    def chat_json(
        self,
        system: str,
        user: str,
        schema: dict,
        *,
        max_tokens: int,
        temperature: float = 0.0,
        seed: int = 0,
        images: list[bytes] | None = None,
    ) -> dict:
        text = "".join(
            self.stream_json(
                system,
                user,
                schema,
                max_tokens=max_tokens,
                temperature=temperature,
                seed=seed,
                images=images,
            )
        )
        try:
            value = json.loads(keep_latex(text))
        except ValueError as error:
            raise ModelUnavailable("bad_output", "the model did not finish its JSON") from error
        if not isinstance(value, dict):
            raise ModelUnavailable("bad_output", "expected a JSON object")
        return value

    def stream_json(
        self,
        system: str,
        user: str,
        schema: dict,
        *,
        max_tokens: int,
        temperature: float = 0.0,
        seed: int = 0,
        images: list[bytes] | None = None,
    ) -> Iterator[str]:
        """Yield the answer in pieces. Closing the iterator stops the model, and so does the
        event given to stopped_by.

        Raises "bad_output" at the end if the model was cut off, for example by max_tokens.
        """
        body = {
            "model": self.chat_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user, **_pictures(images)},
            ],
            "format": schema,
            "think": False,
            "stream": True,
            "keep_alive": KEEP_ALIVE,
            # A prompt that does not fit is an error; by default passages would vanish silently.
            "truncate": False,
            "shift": False,
            "options": {
                "num_ctx": CONTEXT_TOKENS,
                "num_predict": max_tokens,
                "temperature": temperature,
                "seed": seed,
                # qwen3.5 ships with 1.5, which steers it away from repeating the page's words.
                "presence_penalty": 0,
            },
        }
        self._raise_if_stopped()
        with _failures():
            self._require_local(self.chat_model)
        with _failures(), self._http.stream("POST", "/api/chat", json=body) as response:
            _check(response)
            for line in response.iter_lines():
                self._raise_if_stopped()
                row = json.loads(line)
                if "error" in row:
                    raise ModelUnavailable("bad_output", str(row["error"]))
                if text := row["message"].get("content"):
                    yield text
                if row.get("done_reason") == "stop":
                    return
            raise ModelUnavailable("bad_output", "the model was cut off")

    def _raise_if_stopped(self) -> None:
        if self._stopped.is_set():
            raise ModelUnavailable("stopped")

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        """One L2-normalised float32 row per text."""
        if not texts:
            return np.zeros((0, 0), dtype=np.float32)
        body = {
            "model": self.embed_model,
            "input": texts,
            "keep_alive": KEEP_ALIVE,
            "options": {"num_ctx": EMBED_CONTEXT_TOKENS},
        }
        with _failures():
            self._require_local(self.embed_model)
            response = self._http.post("/api/embed", json=body)
            _check(response)
            vectors = np.array(response.json()["embeddings"], dtype=np.float32)
        if vectors.ndim != 2 or len(vectors) != len(texts):
            raise ModelUnavailable("bad_output", "unexpected embedding shape")
        lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors / np.maximum(lengths, 1e-12)

    def embed_query(self, text: str) -> np.ndarray:
        return self.embed_documents([QUERY_PREFIX + text])[0]


def as_data(label: str, text: str, note: str = "") -> str:
    """Wrap untrusted text for a prompt in marks that the text itself cannot contain."""
    text = text.replace("⟦", "[").replace("⟧", "]")
    # "<|im_end|>" and "<think>" are control tokens of the chat template; a space defuses them.
    text = re.sub(r"<(?=[|/a-zA-Z])", "< ", text)
    opening = f"{label} · {note}" if note else label
    return f"⟦{opening}⟧\n{text}\n⟦/{label}⟧"


def _pictures(images: list[bytes] | None) -> dict:
    """PNG pictures for a model that can see, as Ollama takes them."""
    if not images:
        return {}
    return {"images": [base64.b64encode(image).decode("ascii") for image in images]}


def _installed(model: str, names: list[str]) -> bool:
    return model in names or f"{model}:latest" in names


def _check(response: httpx.Response) -> None:
    if response.is_success:
        return
    detail = response.read().decode("utf-8", "replace")[:300]
    raise ModelUnavailable("model_missing" if response.status_code == 404 else "bad_output", detail)


@contextmanager
def _failures() -> Iterator[None]:
    try:
        yield
    except (httpx.ConnectError, httpx.ConnectTimeout) as error:
        raise ModelUnavailable("not_running", str(error)) from error
    except httpx.TimeoutException as error:
        raise ModelUnavailable("timeout", str(error)) from error
    except httpx.HTTPStatusError as error:
        raise ModelUnavailable("bad_output", str(error)) from error
    except httpx.TransportError as error:  # the server went away in the middle
        raise ModelUnavailable("not_running", str(error)) from error
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise ModelUnavailable("bad_output", str(error)) from error
