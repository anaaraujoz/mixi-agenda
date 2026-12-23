"""Full TDD tests for GoogleCalendarGateway (If-Match 412, client event ID, reminders, accents, 401)."""

from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, date, datetime

import httpx
import pytest


def _conn():
    from mixi.google_integration.calendar_gateway import GoogleConnectionContext

    return GoogleConnectionContext(
        user_id=uuid.uuid4(),
        connection_id=uuid.uuid4(),
        google_account_sub="sub-cal-user",
        calendar_id="primary",
    )


async def _token(_conn) -> str:
    return "ya29.cal-token"


async def test_create_event_persists_client_id_private_props_reminders_and_accents():
    from mixi.google_integration.calendar_gateway import (
        CalendarEventPayload,
        GoogleCalendarGateway,
        generate_client_calendar_event_id,
    )

    item_id = uuid.uuid4()
    client_event_id = generate_client_calendar_event_id(item_id)
    assert re.fullmatch(r"[a-v0-9]{5,1024}", client_event_id)

    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        body = json.loads(request.content.decode("utf-8"))
        assert body["id"] == client_event_id
        assert body["summary"] == "Dentista — São Paulo (Avó)"
        assert body["description"] == "Levar radiografias de João"
        assert body["extendedProperties"]["private"]["mixiItemId"] == str(item_id)
        assert body["reminders"] == {
            "useDefault": False,
            "overrides": [{"method": "popup", "minutes": 60}],
        }
        return httpx.Response(
            200,
            json={
                "id": client_event_id,
                "etag": '"etag-v1"',
                "updated": "2027-05-04T15:00:00.000Z",
                "reminders": body["reminders"],
            },
        )

    payload = CalendarEventPayload(
        title="Dentista — São Paulo (Avó)",
        notes="Levar radiografias de João",
        starts_at=datetime(2027, 5, 7, 15, 0, tzinfo=UTC),
        ends_at=datetime(2027, 5, 7, 16, 0, tzinfo=UTC),
        entry_timezone="America/Sao_Paulo",
        reminder_minutes=60,
    )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gw = GoogleCalendarGateway(client, _token)
        result = await gw.create_event(
            _conn(),
            payload,
            client_event_id,
            {"mixiItemId": str(item_id)},
        )
        assert result.external_id == client_event_id
        assert result.external_etag == '"etag-v1"'
        assert result.reminder_minutes == 60
        assert len(requests) == 1


async def test_create_event_409_returns_existing_when_mixi_item_matches_or_raises():
    from mixi.google_integration.calendar_gateway import (
        CalendarEventAlreadyExistsError,
        CalendarEventPayload,
        GoogleCalendarGateway,
        generate_client_calendar_event_id,
    )

    cid = generate_client_calendar_event_id(uuid.uuid4())
    payload = CalendarEventPayload(
        title="Dentista",
        starts_at=datetime(2027, 5, 7, 15, 0, tzinfo=UTC),
        ends_at=datetime(2027, 5, 7, 16, 0, tzinfo=UTC),
        entry_timezone="America/Sao_Paulo",
    )
    existing_mixi_id = {"value": "item-123"}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(409, json={"error": {"code": 409}})
        return httpx.Response(
            200,
            json={
                "id": cid,
                "etag": '"etag-existing"',
                "status": "confirmed",
                "summary": "Dentista",
                "extendedProperties": {"private": {"mixiItemId": existing_mixi_id["value"]}},
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gw = GoogleCalendarGateway(client, _token)
        res = await gw.create_event(_conn(), payload, cid, {"mixiItemId": "item-123"})
        assert res.external_id == cid
        assert res.external_etag == '"etag-existing"'

        existing_mixi_id["value"] = "someone-else"
        with pytest.raises(CalendarEventAlreadyExistsError):
            await gw.create_event(_conn(), payload, cid, {"mixiItemId": "item-123"})


async def test_update_and_delete_send_if_match_and_convert_412_without_retry():
    """TDD Invariant #4: HTTP 412 raises PreconditionFailedError in exactly 1 HTTP request."""
    from mixi.google_integration.calendar_gateway import (
        CalendarEventPayload,
        GoogleCalendarGateway,
        PreconditionFailedError,
    )

    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(412, json={"error": {"code": 412}})

    payload = CalendarEventPayload(
        title="Dentista remarcado",
        starts_at=datetime(2027, 5, 7, 16, 0, tzinfo=UTC),
        ends_at=datetime(2027, 5, 7, 17, 0, tzinfo=UTC),
        entry_timezone="America/Sao_Paulo",
        reminder_minutes=30,
    )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gw = GoogleCalendarGateway(client, _token)

        with pytest.raises(ValueError):
            await gw.update_event(_conn(), payload, "evt-1", "")
        with pytest.raises(ValueError):
            await gw.delete_event(_conn(), "evt-1", "   ")

        with pytest.raises(PreconditionFailedError):
            await gw.update_event(_conn(), payload, "evt-1", '"etag-v1"')
        assert len(calls) == 1
        assert calls[0].method == "PATCH"
        assert calls[0].headers["If-Match"] == '"etag-v1"'

        calls.clear()
        with pytest.raises(PreconditionFailedError):
            await gw.delete_event(_conn(), "evt-1", '"etag-v2"')
        assert len(calls) == 1
        assert calls[0].method == "DELETE"
        assert calls[0].headers["If-Match"] == '"etag-v2"'


async def test_get_event_maps_present_deleted_unavailable_and_all_day_round_trip():
    from mixi.google_integration.calendar_gateway import (
        CalendarEventPayload,
        GoogleCalendarGateway,
    )

    mode = {"case": "present"}
    captured_body: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            captured_body.update(json.loads(request.content.decode("utf-8")))
            return httpx.Response(200, json={"id": "0123456789abcdef", "etag": '"etag-ad"'})
        c = mode["case"]
        if c == "present":
            return httpx.Response(
                200,
                json={
                    "id": "evt-1",
                    "status": "confirmed",
                    "etag": '"etag-9"',
                    "summary": "Feriado em Manaus",
                    "start": {"date": "2027-05-04"},
                    "end": {"date": "2027-05-06"},  # inclusive end is 2027-05-05
                    "reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": 120}]},
                    "extendedProperties": {"private": {"mixiItemId": "abc"}},
                },
            )
        if c == "cancelled":
            return httpx.Response(200, json={"id": "evt-1", "status": "cancelled"})
        if c == "not_found":
            return httpx.Response(404)
        if c == "gone":
            return httpx.Response(410)
        return httpx.Response(503)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gw = GoogleCalendarGateway(client, _token)

        await gw.create_event(
            _conn(),
            CalendarEventPayload(
                title="Viagem",
                all_day_start_date=date(2027, 5, 4),
                all_day_end_date=date(2027, 5, 4),
                entry_timezone="America/Manaus",
            ),
            "0123456789abcdef",
            {"mixiItemId": "item-all-day"},
        )
        assert captured_body["start"] == {"date": "2027-05-04"}
        assert captured_body["end"] == {"date": "2027-05-05"}

        s_present = await gw.get_event(_conn(), "evt-1")
        assert s_present.remote_state == "present"
        assert s_present.all_day_start_date == date(2027, 5, 4)
        assert s_present.all_day_end_date == date(2027, 5, 5)
        assert s_present.reminder_minutes == 120
        assert s_present.private_properties == {"mixiItemId": "abc"}

        for deleted_case in ("cancelled", "not_found", "gone"):
            mode["case"] = deleted_case
            assert (await gw.get_event(_conn(), "evt-1")).remote_state == "deleted"

        mode["case"] = "unavailable"
        assert (await gw.get_event(_conn(), "evt-1")).remote_state == "unavailable"


async def test_list_window_sync_token_pagination_and_401_reauth():
    from mixi.google_integration.auth_service import GoogleReauthRequiredError
    from mixi.google_integration.calendar_gateway import (
        GoogleCalendarGateway,
        GoogleSyncTokenExpiredError,
    )

    seen_params: list[dict[str, str]] = []
    mode = {"case": "sync"}

    def handler(request: httpx.Request) -> httpx.Response:
        seen_params.append(dict(request.url.params))
        if mode["case"] == "gone":
            return httpx.Response(410)
        if mode["case"] == "unauth":
            return httpx.Response(401)
        if "pageToken" not in request.url.params:
            return httpx.Response(
                200,
                json={
                    "items": [{"id": "e1", "status": "confirmed", "etag": '"1"', "summary": "Um"}],
                    "nextPageToken": "p2",
                },
            )
        return httpx.Response(
            200,
            json={
                "items": [{"id": "e2", "status": "cancelled", "etag": '"2"'}],
                "nextSyncToken": "sync-next",
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gw = GoogleCalendarGateway(client, _token)
        res = await gw.list_window(
            _conn(),
            start=datetime(2027, 5, 1, 0, 0, tzinfo=UTC),
            end=datetime(2027, 5, 8, 0, 0, tzinfo=UTC),
            sync_token="sync-prev",
        )
        assert [e.external_id for e in res.events] == ["e1", "e2"]
        assert res.events[1].remote_state == "deleted"
        assert res.next_sync_token == "sync-next"
        assert seen_params[0]["syncToken"] == "sync-prev"
        assert seen_params[0]["showDeleted"] == "true"
        assert "timeMin" not in seen_params[0]
        assert "timeMax" not in seen_params[0]

        mode["case"] = "gone"
        with pytest.raises(GoogleSyncTokenExpiredError):
            await gw.list_window(_conn(), sync_token="stale")

        mode["case"] = "unauth"
        with pytest.raises(GoogleReauthRequiredError):
            await gw.list_window(_conn())


async def test_calendar_rejects_unsafe_writes_before_auth():
    from mixi.google_integration.calendar_gateway import CalendarEventPayload, GoogleCalendarGateway

    async def no_token(_):
        pytest.fail("Invalid write requested credentials")

    async with httpx.AsyncClient() as client:
        gw = GoogleCalendarGateway(client, no_token)
        entry = CalendarEventPayload(title="Café", all_day_start_date=date(2027, 1, 1))
        for bad in ("*", 'W/"weak"', '"one", "two"', '"tag"\r\nX: y', "unquoted"):
            with pytest.raises(ValueError):
                await gw.update_event(_conn(), entry, "id", bad)
            with pytest.raises(ValueError):
                await gw.delete_event(_conn(), "id", bad)
        for bad in ("abcd", "abcdw", "ABCDE", "a" * 1025):
            with pytest.raises(ValueError):
                await gw.create_event(_conn(), entry, bad, {"mixiItemId": "abc"})
        for props in (None, {}, {"mixiItemId": " "}):
            with pytest.raises(ValueError):
                await gw.create_event(_conn(), entry, "abcde", props)


async def test_calendar_bounded_consistent_pulls_and_malformed_responses():
    from mixi.google_integration.calendar_gateway import GoogleCalendarGateway, GoogleUpstreamError

    calls = []
    body = {"items": [], "nextSyncToken": "s"}

    def handler(request):
        calls.append(dict(request.url.params))
        return httpx.Response(200, json=body)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gw = GoogleCalendarGateway(client, _token)
        await gw.list_window(_conn())
        await gw.list_window(_conn(), sync_token="s")
        assert all(p.get("singleEvents") == "true" for p in calls)
        body = {"nextPageToken": "more"}
        with pytest.raises(GoogleUpstreamError):
            await gw.list_window(_conn(), max_pages=2)
        assert len(calls) == 4
        for body in ({}, {"id": "other"}, {"id": "evt", "start": {"date": "CANARY"}}):
            assert (await gw.get_event(_conn(), "evt")).remote_state == "unavailable"
        body = {"items": [{"id": "evt", "start": {"date": "CANARY"}}], "nextSyncToken": "s"}
        with pytest.raises(GoogleUpstreamError) as error:
            await gw.list_window(_conn())
        assert "CANARY" not in str(error.value)


async def test_calendar_writes_reject_mismatched_ids_and_surface_provider_auth():
    from mixi.google_integration.auth_service import GoogleReauthRequiredError, GoogleUpstreamError
    from mixi.google_integration.calendar_gateway import CalendarEventPayload, GoogleCalendarGateway

    def handler(request):
        return httpx.Response(status, json={"id": "other"})

    entry = CalendarEventPayload(title="Feriado", all_day_start_date=date(2027, 1, 1))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gw = GoogleCalendarGateway(client, _token)
        for status, error in ((401, GoogleReauthRequiredError), (200, GoogleUpstreamError)):
            with pytest.raises(error):
                await gw.create_event(_conn(), entry, "abcde", {"mixiItemId": "one"})
            with pytest.raises(error):
                await gw.update_event(_conn(), entry, "abcde", '"v1"')
        status = 401
        with pytest.raises(GoogleReauthRequiredError):
            await gw.get_event(_conn(), "abcde")
        with pytest.raises(GoogleReauthRequiredError):
            await gw.delete_event(_conn(), "abcde", '"v1"')
