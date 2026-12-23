"""Async Google Tasks API v1 date-only gateway with no POST retries and conservative reconciliation."""

from __future__ import annotations

import re
import unicodedata
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, Field

from mixi.google_integration.auth_service import GoogleReauthRequiredError, GoogleUpstreamError
from mixi.google_integration.calendar_gateway import (
    AccessTokenProvider,
    GoogleConnectionContext,
    RemoteResourceNotFoundError,
    RemoteSyncResult,
)

DEFAULT_TASKS_API_BASE_URL = "https://tasks.googleapis.com/tasks/v1"
_DUE_DATE_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})(?:T|$)")


class TaskCreateOutcomeUnknownError(RuntimeError):
    """Raised when tasks.insert may have committed remotely without a confirmed response."""


def format_google_task_due(due_date: date | None) -> str | None:
    """Serialize a date-only due field as YYYY-MM-DDT00:00:00.000Z without timezone shifts."""
    if due_date is None:
        return None
    return f"{due_date.isoformat()}T00:00:00.000Z"


def parse_google_task_due(raw_due: str | None) -> date | None:
    """Parse Google Tasks RFC 3339 due date strictly by calendar day, ignoring time/offset."""
    if raw_due is None or not isinstance(raw_due, str):
        return None
    raw_due = raw_due.strip()
    match = _DUE_DATE_PREFIX_RE.match(raw_due)
    if match is None:
        return None
    try:
        if len(raw_due) == 10:
            return date.fromisoformat(raw_due)
        parsed = datetime.fromisoformat(raw_due)
        return parsed.date() if parsed.tzinfo is not None else None
    except ValueError:
        return None


def _parse_rfc3339(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw:
        return None
    normalized = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def _format_rfc3339_utc(value: datetime) -> str:
    utc_val = value.astimezone(UTC) if value.tzinfo is not None else value.replace(tzinfo=UTC)
    return utc_val.strftime("%Y-%m-%dT%H:%M:%SZ")


def _matching_title(text: str) -> str:
    """Canonical Unicode NFC match key preserving accents (e.g., 'Avó' != 'Avô')."""
    return unicodedata.normalize("NFC", text).strip().casefold()


class TaskCreatePayload(BaseModel):
    """Date-only Google Tasks creation payload (forbids local_scheduled_time and deadline)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str
    notes: str | None = None
    due_date: date | None = None
    is_completed: bool = False


class TaskPatchPayload(BaseModel):
    """Date-only partial update payload (forbids local_scheduled_time and deadline)."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    notes: str | None = None
    due_date: date | None = None
    is_completed: bool | None = None


class GoogleTaskItem(BaseModel):
    """Normalized Google Tasks API v1 resource."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    external_id: str
    external_etag: str | None = None
    title: str
    notes: str | None = None
    due_date: date | None = None
    is_completed: bool = False
    deleted: bool = False
    hidden: bool = False
    updated_at: datetime | None = None


class TasksListResult(BaseModel):
    """Paginated Google Tasks list response."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    tasks: list[GoogleTaskItem]
    next_page_token: str | None = None


class AmbiguousTaskCreateItem(BaseModel):
    """Durable item context for conservative read-only reconciliation of tasks.insert."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str
    notes: str | None = None
    due_date: date | None = None
    is_completed: bool = False
    confirmed_at: datetime
    already_linked_external_ids: frozenset[str] = Field(default_factory=frozenset)


class ReconciliationOutcome(BaseModel):
    """Result of non-inserting reconciliation for an ambiguous Google Tasks creation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["matched", "ambiguous", "unresolved"]
    matched_task: GoogleTaskItem | None = None
    candidate_external_ids: list[str] = Field(default_factory=list)
    pages_scanned: int = 0
    truncated: bool = False


def _parse_task_item(raw: dict[str, Any]) -> GoogleTaskItem:
    external_id = raw.get("id")
    due = parse_google_task_due(raw.get("due"))
    updated = _parse_rfc3339(raw.get("updated"))
    if (
        not isinstance(external_id, str) or not external_id.strip()
        or (raw.get("due") is not None and due is None)
        or (raw.get("updated") is not None and updated is None)
        or (raw.get("notes") is not None and not isinstance(raw["notes"], str))
        or raw.get("status", "needsAction") not in ("completed", "needsAction")
    ):
        raise GoogleUpstreamError(retryable=True)
    return GoogleTaskItem(
        external_id=external_id,
        external_etag=raw.get("etag") if isinstance(raw.get("etag"), str) else None,
        title=raw.get("title") if isinstance(raw.get("title"), str) else "",
        notes=raw.get("notes") if isinstance(raw.get("notes"), str) else None,
        due_date=due,
        is_completed=raw.get("status") == "completed",
        deleted=bool(raw.get("deleted", False)),
        hidden=bool(raw.get("hidden", False)),
        updated_at=updated,
    )


class GoogleTasksGateway:
    """Async Google Tasks API v1 date-only adapter respecting FR-12 boundaries."""

    def __init__(
        self,
        http_client: httpx.AsyncClient,
        token_provider: AccessTokenProvider,
        *,
        base_url: str = DEFAULT_TASKS_API_BASE_URL,
        timeout_sec: float = 10.0,
    ) -> None:
        self._http_client = http_client
        self._token_provider = token_provider
        self._base_url = base_url.rstrip("/")
        self._timeout_sec = timeout_sec

    def _tasks_url(self, tasklist_id: str, external_id: str | None = None) -> str:
        list_seg = quote(tasklist_id, safe="")
        base = f"{self._base_url}/lists/{list_seg}/tasks"
        if external_id is not None:
            return f"{base}/{quote(external_id, safe='')}"
        return base

    async def _auth_headers(self, conn: GoogleConnectionContext) -> dict[str, str]:
        token = await self._token_provider(conn)
        return {"Authorization": f"Bearer {token}"}

    async def list_tasks(
        self,
        conn: GoogleConnectionContext,
        *,
        show_completed: bool = True,
        show_hidden: bool = True,
        updated_min: datetime | None = None,
        page_token: str | None = None,
        max_results: int = 100,
    ) -> TasksListResult:
        """Fetch tasks with showCompleted=true&showHidden=true by default."""
        params: dict[str, str] = {
            "showCompleted": "true" if show_completed else "false",
            "showHidden": "true" if show_hidden else "false",
            "maxResults": str(max_results),
        }
        if updated_min is not None:
            params["updatedMin"] = _format_rfc3339_utc(updated_min)
        if page_token is not None:
            params["pageToken"] = page_token

        url = self._tasks_url(conn.tasklist_id)
        headers = await self._auth_headers(conn)
        try:
            response = await self._http_client.get(
                url,
                params=params,
                headers=headers,
                timeout=self._timeout_sec,
                follow_redirects=False,
            )
        except httpx.HTTPError:
            raise GoogleUpstreamError(retryable=True) from None

        if response.status_code == 401:
            raise GoogleReauthRequiredError()
        if response.status_code != 200:
            raise GoogleUpstreamError(retryable=response.status_code >= 500 or response.status_code == 429)

        try:
            payload = response.json()
        except (ValueError, RecursionError):
            raise GoogleUpstreamError(retryable=True) from None

        if not isinstance(payload, dict):
            raise GoogleUpstreamError(retryable=True)
        items = payload.get("items", [])
        next_token = payload.get("nextPageToken")
        if (
            not isinstance(items, list) or any(not isinstance(item, dict) for item in items)
            or (next_token is not None and (not isinstance(next_token, str) or not next_token.strip()))
        ):
            raise GoogleUpstreamError(retryable=True)
        return TasksListResult(tasks=[_parse_task_item(item) for item in items], next_page_token=next_token)

    async def create_task(
        self,
        conn: GoogleConnectionContext,
        payload: TaskCreatePayload,
    ) -> RemoteSyncResult:
        """Execute a single non-retried tasks.insert request with date-only due mapping."""
        body: dict[str, Any] = {
            "title": payload.title,
            "status": "completed" if payload.is_completed else "needsAction",
        }
        if payload.notes is not None:
            body["notes"] = payload.notes
        formatted_due = format_google_task_due(payload.due_date)
        if formatted_due is not None:
            body["due"] = formatted_due

        url = self._tasks_url(conn.tasklist_id)
        headers = await self._auth_headers(conn)

        # Exactly one POST attempt: never auto-retry ambiguous inserts.
        try:
            response = await self._http_client.post(
                url,
                json=body,
                headers=headers,
                timeout=self._timeout_sec,
                follow_redirects=False,
            )
        except httpx.HTTPError:
            raise TaskCreateOutcomeUnknownError("Google Tasks insert outcome is unknown.") from None

        if response.status_code == 401:
            raise GoogleReauthRequiredError()
        if response.status_code >= 500 or response.status_code == 408 or (
            response.is_success and response.status_code not in {200, 201}
        ):
            raise TaskCreateOutcomeUnknownError("Google Tasks insert outcome is unknown.")
        if response.status_code not in {200, 201}:
            raise GoogleUpstreamError(retryable=response.status_code == 429)

        try:
            data = response.json()
        except (ValueError, RecursionError):
            raise TaskCreateOutcomeUnknownError("Google Tasks insert returned malformed JSON.") from None

        external_id = data.get("id") if isinstance(data, dict) else None
        if not isinstance(external_id, str) or not external_id.strip():
            raise TaskCreateOutcomeUnknownError("Google Tasks insert omitted task identifier.")

        return RemoteSyncResult(
            external_id=external_id,
            external_etag=data.get("etag") if isinstance(data.get("etag"), str) else None,
            updated_at=_parse_rfc3339(data.get("updated")),
        )

    async def patch_task(
        self,
        conn: GoogleConnectionContext,
        external_id: str,
        payload: TaskPatchPayload,
    ) -> RemoteSyncResult:
        """Partially PATCH only explicitly supplied fields, leaving deadline untouched."""
        body: dict[str, Any] = {}
        fields_set = payload.model_fields_set

        if "title" in fields_set:
            body["title"] = payload.title
        if "notes" in fields_set:
            body["notes"] = payload.notes
        if "due_date" in fields_set:
            body["due"] = format_google_task_due(payload.due_date)
        if "is_completed" in fields_set and payload.is_completed is not None:
            if payload.is_completed:
                body["status"] = "completed"
            else:
                body["status"] = "needsAction"
                body["completed"] = None

        url = self._tasks_url(conn.tasklist_id, external_id)
        headers = await self._auth_headers(conn)
        try:
            response = await self._http_client.patch(
                url,
                json=body,
                headers=headers,
                timeout=self._timeout_sec,
                follow_redirects=False,
            )
        except httpx.HTTPError:
            raise GoogleUpstreamError(retryable=True) from None

        if response.status_code == 401:
            raise GoogleReauthRequiredError()
        if response.status_code in {404, 410}:
            raise RemoteResourceNotFoundError("Google Task no longer exists.")
        if response.status_code != 200:
            raise GoogleUpstreamError(retryable=response.status_code >= 500 or response.status_code == 429)

        try:
            data = response.json()
        except (ValueError, RecursionError):
            raise GoogleUpstreamError(retryable=True) from None

        if not isinstance(data, dict) or data.get("id") != external_id:
            raise GoogleUpstreamError(retryable=True)
        return RemoteSyncResult(
            external_id=external_id,
            external_etag=data.get("etag") if isinstance(data.get("etag"), str) else None,
            updated_at=_parse_rfc3339(data.get("updated")),
        )

    async def reconcile_ambiguous_create(
        self,
        conn: GoogleConnectionContext,
        item: AmbiguousTaskCreateItem,
        *,
        clock_skew_seconds: int = 300,
        max_pages: int = 10,
    ) -> ReconciliationOutcome:
        """Bounded read-only reconciliation for tasks.insert; never issues a POST."""
        if type(max_pages) is not int or max_pages < 1:
            raise ValueError("Expected a positive page limit.")
        if type(clock_skew_seconds) is not int or clock_skew_seconds < 0:
            raise ValueError("Expected a nonnegative clock skew.")
        confirmed = item.confirmed_at
        if confirmed.tzinfo is None:
            confirmed = confirmed.replace(tzinfo=UTC)
        updated_min = confirmed.astimezone(UTC) - timedelta(seconds=clock_skew_seconds)
        target_notes = unicodedata.normalize("NFC", item.notes or "")
        target_title = _matching_title(item.title)
        matches: list[GoogleTaskItem] = []
        page_token: str | None = None
        pages_scanned = 0
        truncated = False

        while pages_scanned < max_pages:
            page = await self.list_tasks(
                conn,
                show_completed=True,
                show_hidden=True,
                updated_min=updated_min,
                page_token=page_token,
            )
            pages_scanned += 1

            for task in page.tasks:
                if task.deleted or task.external_id in item.already_linked_external_ids:
                    continue
                if (
                    _matching_title(task.title) == target_title
                    and task.due_date == item.due_date
                    and task.is_completed == item.is_completed
                    and unicodedata.normalize("NFC", task.notes or "") == target_notes
                    and (task.updated_at is None or task.updated_at >= updated_min)
                ):
                    matches.append(task)

            if page.next_page_token is None:
                break
            page_token = page.next_page_token
        else:
            truncated = True

        if len(matches) == 1 and not truncated:
            return ReconciliationOutcome(
                status="matched",
                matched_task=matches[0],
                candidate_external_ids=[matches[0].external_id],
                pages_scanned=pages_scanned,
                truncated=False,
            )
        if len(matches) > 1:
            return ReconciliationOutcome(
                status="ambiguous",
                matched_task=None,
                candidate_external_ids=[m.external_id for m in matches],
                pages_scanned=pages_scanned,
                truncated=truncated,
            )
        return ReconciliationOutcome(
            status="unresolved",
            matched_task=None,
            candidate_external_ids=[m.external_id for m in matches],
            pages_scanned=pages_scanned,
            truncated=truncated,
        )
