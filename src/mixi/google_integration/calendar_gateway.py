"""Async Google Calendar API v3 gateway with If-Match ETags and client-supplied event IDs."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal
from urllib.parse import quote
from uuid import UUID

import httpx
from pydantic import BaseModel, ConfigDict, Field

from mixi.google_integration.auth_service import GoogleReauthRequiredError, GoogleUpstreamError

DEFAULT_CALENDAR_API_BASE_URL = "https://www.googleapis.com/calendar/v3"


class PreconditionFailedError(RuntimeError):
    """Raised on HTTP 412 so callers refresh conflict proposals without silent overwrite."""


class RemoteResourceNotFoundError(RuntimeError):
    """Raised when a targeted Google Calendar event returns 404 or 410."""


class CalendarEventAlreadyExistsError(RuntimeError):
    """Raised on HTTP 409 when existing event identity does not match Mixi item metadata."""


class GoogleSyncTokenExpiredError(RuntimeError):
    """Raised on HTTP 410 during incremental syncToken listing."""


class GoogleConnectionContext(BaseModel):
    """Scoped Google account/collection target passed into Calendar and Tasks gateways."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    user_id: UUID
    connection_id: UUID
    google_account_sub: str
    calendar_id: str = "primary"
    tasklist_id: str = "@default"


class CalendarEventPayload(BaseModel):
    """Structured appointment payload sent to Google Calendar API v3."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str
    notes: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    entry_timezone: str | None = None
    all_day_start_date: date | None = None
    all_day_end_date: date | None = None
    reminder_minutes: int | None = Field(default=None, ge=0, le=40320)


class RemoteEventState(BaseModel):
    """Normalized Google Calendar event state."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    external_id: str
    remote_state: Literal["present", "deleted", "unavailable"]
    external_etag: str | None = None
    title: str | None = None
    notes: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    all_day_start_date: date | None = None
    all_day_end_date: date | None = None
    reminder_minutes: int | None = None
    updated_at: datetime | None = None
    private_properties: dict[str, str] = Field(default_factory=dict)


class CalendarWindowResult(BaseModel):
    """Paginated Calendar window or syncToken response."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    events: list[RemoteEventState]
    next_sync_token: str | None = None


class RemoteSyncResult(BaseModel):
    """Normalized external write result shared by Calendar and Tasks gateways."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    external_id: str
    external_etag: str | None = None
    updated_at: datetime | None = None
    reminder_minutes: int | None = None


class RemoteDeleteResult(BaseModel):
    """Normalized remote delete acknowledgement."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    external_id: str
    deleted: bool = True


AccessTokenProvider = Callable[[GoogleConnectionContext], Awaitable[str]]


def generate_client_calendar_event_id(item_id: UUID) -> str:
    """Return a deterministic Google Calendar base32hex-compatible event ID ([a-v0-9])."""
    return f"b0{item_id.hex}"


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


def _extract_reminder_minutes(raw_reminders: Any) -> int | None:
    if not isinstance(raw_reminders, dict):
        return None
    if raw_reminders.get("useDefault") is not False:
        return None
    overrides = raw_reminders.get("overrides")
    if not isinstance(overrides, list):
        return None
    popup = next(
        (item for item in overrides if isinstance(item, dict) and item.get("method") == "popup"),
        None,
    )
    chosen = popup or next((item for item in overrides if isinstance(item, dict)), None)
    minutes = chosen.get("minutes") if isinstance(chosen, dict) else None
    if isinstance(minutes, int) and not isinstance(minutes, bool) and 0 <= minutes <= 40320:
        return minutes
    return None


def _parse_event_resource(raw: Mapping[str, Any], *, fallback_id: str = "") -> RemoteEventState:
    external_id = str(raw.get("id") or fallback_id)
    etag = raw.get("etag") if isinstance(raw.get("etag"), str) else None
    status = raw.get("status")
    if status == "cancelled":
        return RemoteEventState(
            external_id=external_id,
            remote_state="deleted",
            external_etag=etag,
            updated_at=_parse_rfc3339(raw.get("updated")),
        )

    start_obj = raw.get("start") if isinstance(raw.get("start"), dict) else {}
    end_obj = raw.get("end") if isinstance(raw.get("end"), dict) else {}
    starts_at = _parse_rfc3339(start_obj.get("dateTime"))
    ends_at = _parse_rfc3339(end_obj.get("dateTime"))

    all_day_start: date | None = None
    all_day_end: date | None = None
    if isinstance(start_obj.get("date"), str):
        all_day_start = date.fromisoformat(start_obj["date"])
        if isinstance(end_obj.get("date"), str):
            raw_end_date = date.fromisoformat(end_obj["date"])
            # Google Calendar all-day end.date is exclusive; convert to inclusive.
            all_day_end = (
                raw_end_date - timedelta(days=1) if raw_end_date > all_day_start else all_day_start
            )
        else:
            all_day_end = all_day_start

    ext_props = raw.get("extendedProperties")
    raw_private = ext_props.get("private") if isinstance(ext_props, dict) else None
    private_properties = (
        {str(k): str(v) for k, v in raw_private.items()}
        if isinstance(raw_private, dict)
        else {}
    )

    return RemoteEventState(
        external_id=external_id,
        remote_state="present",
        external_etag=etag,
        title=raw.get("summary") if isinstance(raw.get("summary"), str) else None,
        notes=raw.get("description") if isinstance(raw.get("description"), str) else None,
        starts_at=starts_at,
        ends_at=ends_at,
        all_day_start_date=all_day_start,
        all_day_end_date=all_day_end,
        reminder_minutes=_extract_reminder_minutes(raw.get("reminders")),
        updated_at=_parse_rfc3339(raw.get("updated")),
        private_properties=private_properties,
    )


def _serialize_event_body(
    entry: CalendarEventPayload,
    *,
    client_event_id: str | None = None,
    private_props: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {"summary": entry.title}
    if client_event_id is not None:
        body["id"] = client_event_id
    if entry.notes is not None:
        body["description"] = entry.notes

    if entry.all_day_start_date is not None:
        inclusive_end = entry.all_day_end_date or entry.all_day_start_date
        body["start"] = {"date": entry.all_day_start_date.isoformat()}
        # Google Calendar requires exclusive end.date for all-day events.
        body["end"] = {"date": (inclusive_end + timedelta(days=1)).isoformat()}
    elif entry.starts_at is not None:
        start_field: dict[str, Any] = {"dateTime": entry.starts_at.isoformat()}
        if entry.entry_timezone:
            start_field["timeZone"] = entry.entry_timezone
        body["start"] = start_field

        end_dt = entry.ends_at or entry.starts_at
        end_field: dict[str, Any] = {"dateTime": end_dt.isoformat()}
        if entry.entry_timezone:
            end_field["timeZone"] = entry.entry_timezone
        body["end"] = end_field

    if entry.reminder_minutes is not None:
        body["reminders"] = {
            "useDefault": False,
            "overrides": [{"method": "popup", "minutes": entry.reminder_minutes}],
        }

    if private_props:
        body["extendedProperties"] = {"private": dict(private_props)}

    return body


def _require_if_match_etag(if_match_etag: str) -> str:
    if not isinstance(if_match_etag, str) or not if_match_etag.strip():
        raise ValueError("if_match_etag must be a non-empty string.")
    return if_match_etag.strip()


class GoogleCalendarGateway:
    """Async Google Calendar API v3 adapter enforcing If-Match concurrency checks."""

    def __init__(
        self,
        http_client: httpx.AsyncClient,
        token_provider: AccessTokenProvider,
        *,
        base_url: str = DEFAULT_CALENDAR_API_BASE_URL,
        timeout_sec: float = 10.0,
    ) -> None:
        self._http_client = http_client
        self._token_provider = token_provider
        self._base_url = base_url.rstrip("/")
        self._timeout_sec = timeout_sec

    def _events_url(self, calendar_id: str, external_id: str | None = None) -> str:
        cal_seg = quote(calendar_id, safe="")
        base = f"{self._base_url}/calendars/{cal_seg}/events"
        if external_id is not None:
            return f"{base}/{quote(external_id, safe='')}"
        return base

    async def _auth_headers(
        self, conn: GoogleConnectionContext, *, extra: Mapping[str, str] | None = None
    ) -> dict[str, str]:
        token = await self._token_provider(conn)
        headers = {"Authorization": f"Bearer {token}"}
        if extra:
            headers.update(extra)
        return headers

    async def list_window(
        self,
        conn: GoogleConnectionContext,
        start: datetime | None = None,
        end: datetime | None = None,
        sync_token: str | None = None,
    ) -> CalendarWindowResult:
        """List events across a time window or via incremental syncToken."""
        events: list[RemoteEventState] = []
        page_token: str | None = None
        next_sync_token: str | None = None
        url = self._events_url(conn.calendar_id)
        headers = await self._auth_headers(conn)

        while True:
            params: dict[str, str] = {"showDeleted": "true"}
            if sync_token is not None:
                params["syncToken"] = sync_token
            else:
                params["singleEvents"] = "true"
                if start is not None:
                    params["timeMin"] = _format_rfc3339_utc(start)
                if end is not None:
                    params["timeMax"] = _format_rfc3339_utc(end)
            if page_token is not None:
                params["pageToken"] = page_token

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
            if response.status_code == 410 and sync_token is not None:
                raise GoogleSyncTokenExpiredError("Google Calendar syncToken expired.")
            if response.status_code != 200:
                raise GoogleUpstreamError(retryable=response.status_code >= 500 or response.status_code == 429)

            try:
                payload = response.json()
            except ValueError:
                raise GoogleUpstreamError(retryable=True) from None

            items = payload.get("items") if isinstance(payload, dict) else None
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict):
                        events.append(_parse_event_resource(item))

            raw_next_page = payload.get("nextPageToken") if isinstance(payload, dict) else None
            if isinstance(raw_next_page, str) and raw_next_page:
                page_token = raw_next_page
                continue

            raw_sync_token = payload.get("nextSyncToken") if isinstance(payload, dict) else None
            if isinstance(raw_sync_token, str) and raw_sync_token:
                next_sync_token = raw_sync_token
            break

        return CalendarWindowResult(events=events, next_sync_token=next_sync_token)

    async def get_event(
        self, conn: GoogleConnectionContext, external_id: str
    ) -> RemoteEventState:
        """Fetch one event and map response into present, deleted, or unavailable."""
        url = self._events_url(conn.calendar_id, external_id)
        headers = await self._auth_headers(conn)
        try:
            response = await self._http_client.get(
                url,
                headers=headers,
                timeout=self._timeout_sec,
                follow_redirects=False,
            )
        except httpx.HTTPError:
            return RemoteEventState(external_id=external_id, remote_state="unavailable")

        if response.status_code == 401:
            raise GoogleReauthRequiredError()
        if response.status_code in {404, 410}:
            return RemoteEventState(external_id=external_id, remote_state="deleted")
        if response.status_code != 200:
            return RemoteEventState(external_id=external_id, remote_state="unavailable")

        try:
            payload = response.json()
        except ValueError:
            return RemoteEventState(external_id=external_id, remote_state="unavailable")
        if not isinstance(payload, dict):
            return RemoteEventState(external_id=external_id, remote_state="unavailable")
        return _parse_event_resource(payload, fallback_id=external_id)

    async def create_event(
        self,
        conn: GoogleConnectionContext,
        entry: CalendarEventPayload,
        client_event_id: str,
        private_props: Mapping[str, str] | None = None,
    ) -> RemoteSyncResult:
        """Create an event using a pre-persisted client event ID and private metadata."""
        url = self._events_url(conn.calendar_id)
        headers = await self._auth_headers(conn)
        body = _serialize_event_body(
            entry,
            client_event_id=client_event_id,
            private_props=private_props,
        )

        try:
            response = await self._http_client.post(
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
        if response.status_code == 409:
            existing = await self.get_event(conn, client_event_id)
            expected_item_id = private_props.get("mixiItemId") if private_props else None
            if (
                existing.remote_state == "present"
                and expected_item_id is not None
                and existing.private_properties.get("mixiItemId") == expected_item_id
            ):
                return RemoteSyncResult(
                    external_id=existing.external_id,
                    external_etag=existing.external_etag,
                    updated_at=existing.updated_at,
                    reminder_minutes=existing.reminder_minutes,
                )
            raise CalendarEventAlreadyExistsError("Calendar event ID already exists.")
        if response.status_code not in {200, 201}:
            raise GoogleUpstreamError(retryable=response.status_code >= 500 or response.status_code == 429)

        try:
            payload = response.json()
        except ValueError:
            raise GoogleUpstreamError(retryable=True) from None

        return RemoteSyncResult(
            external_id=str(payload.get("id") or client_event_id),
            external_etag=payload.get("etag") if isinstance(payload.get("etag"), str) else None,
            updated_at=_parse_rfc3339(payload.get("updated")),
            reminder_minutes=_extract_reminder_minutes(payload.get("reminders")),
        )

    async def update_event(
        self,
        conn: GoogleConnectionContext,
        entry: CalendarEventPayload,
        external_id: str,
        if_match_etag: str,
    ) -> RemoteSyncResult:
        """Conditionally PATCH an event with If-Match; HTTP 412 fails immediately without retry."""
        etag = _require_if_match_etag(if_match_etag)
        url = self._events_url(conn.calendar_id, external_id)
        headers = await self._auth_headers(conn, extra={"If-Match": etag})
        body = _serialize_event_body(entry)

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
        if response.status_code == 412:
            raise PreconditionFailedError("Google Calendar event changed remotely.")
        if response.status_code in {404, 410}:
            raise RemoteResourceNotFoundError("Google Calendar event no longer exists.")
        if response.status_code != 200:
            raise GoogleUpstreamError(retryable=response.status_code >= 500 or response.status_code == 429)

        try:
            payload = response.json()
        except ValueError:
            raise GoogleUpstreamError(retryable=True) from None

        return RemoteSyncResult(
            external_id=str(payload.get("id") or external_id),
            external_etag=payload.get("etag") if isinstance(payload.get("etag"), str) else None,
            updated_at=_parse_rfc3339(payload.get("updated")),
            reminder_minutes=_extract_reminder_minutes(payload.get("reminders")),
        )

    async def delete_event(
        self,
        conn: GoogleConnectionContext,
        external_id: str,
        if_match_etag: str,
    ) -> RemoteDeleteResult:
        """Conditionally DELETE an event with If-Match; HTTP 412 fails immediately without retry."""
        etag = _require_if_match_etag(if_match_etag)
        url = self._events_url(conn.calendar_id, external_id)
        headers = await self._auth_headers(conn, extra={"If-Match": etag})

        try:
            response = await self._http_client.delete(
                url,
                headers=headers,
                timeout=self._timeout_sec,
                follow_redirects=False,
            )
        except httpx.HTTPError:
            raise GoogleUpstreamError(retryable=True) from None

        if response.status_code == 401:
            raise GoogleReauthRequiredError()
        if response.status_code == 412:
            raise PreconditionFailedError("Google Calendar event changed remotely.")
        if response.status_code in {200, 204, 404, 410}:
            return RemoteDeleteResult(external_id=external_id, deleted=True)
        raise GoogleUpstreamError(retryable=response.status_code >= 500 or response.status_code == 429)
