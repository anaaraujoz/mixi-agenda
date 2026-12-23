"""Full TDD tests for GoogleTasksGateway (FR-12 date-only, no POST retries, showCompleted/showHidden, reconcile)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import httpx
import pytest
from pydantic import ValidationError


def _conn():
    from mixi.google_integration.calendar_gateway import GoogleConnectionContext

    return GoogleConnectionContext(
        user_id=uuid.uuid4(),
        connection_id=uuid.uuid4(),
        google_account_sub="sub-tasks-user",
        tasklist_id="@default",
    )


async def _token(_conn) -> str:
    return "ya29.tasks-token"


@pytest.mark.parametrize(
    ("zone_name", "target_date"),
    [
        ("America/Sao_Paulo", date(2027, 5, 7)),       # UTC-03
        ("America/Manaus", date(2027, 5, 7)),          # UTC-04
        ("Pacific/Kiritimati", date(2027, 5, 7)),      # UTC+14
        ("America/Sao_Paulo", date(2018, 11, 4)),      # Historical Brazil DST boundary
        ("America/New_York", date(2027, 3, 14)),       # Spring-forward DST
    ],
)
def test_date_only_due_round_trip_across_timezones_and_dst(zone_name: str, target_date: date):
    """TDD Invariant #8: date-only mapping never shifts calendar day across offsets/DST."""
    from mixi.google_integration.tasks_gateway import (
        format_google_task_due,
        parse_google_task_due,
    )

    _ = ZoneInfo(zone_name)
    raw = format_google_task_due(target_date)
    assert raw == f"{target_date.isoformat()}T00:00:00.000Z"
    assert parse_google_task_due(raw) == target_date
    assert format_google_task_due(None) is None
    assert parse_google_task_due(None) is None


def test_task_payloads_forbid_local_scheduled_time_and_deadline():
    from mixi.google_integration.tasks_gateway import TaskCreatePayload, TaskPatchPayload

    with pytest.raises(ValidationError):
        TaskCreatePayload(title="Entregar trabalho", local_scheduled_time="17:00")  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        TaskCreatePayload(title="Entregar trabalho", deadline="2027-05-07T17:00:00Z")  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        TaskPatchPayload(local_scheduled_time="17:00")  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        TaskPatchPayload(deadline="2027-05-07T17:00:00Z")  # type: ignore[call-arg]


async def test_create_and_patch_task_preserve_accents_omit_undated_due_and_leave_deadline():
    from mixi.google_integration.tasks_gateway import (
        GoogleTasksGateway,
        TaskCreatePayload,
        TaskPatchPayload,
    )

    sent_bodies: list[tuple[str, dict]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        sent_bodies.append((request.method, body))
        return httpx.Response(200, json={"id": "task-1", "etag": '"t-etag-1"'})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gw = GoogleTasksGateway(client, _token)

        # Dated task with accented pt-BR title.
        r1 = await gw.create_task(
            _conn(),
            TaskCreatePayload(
                title="Entregar relatório — sexta-feira às 17h",
                notes="Revisar café da manhã",
                due_date=date(2027, 5, 7),
            ),
        )
        assert r1.external_id == "task-1"
        assert sent_bodies[0][0] == "POST"
        assert sent_bodies[0][1]["due"] == "2027-05-07T00:00:00.000Z"
        assert sent_bodies[0][1]["title"] == "Entregar relatório — sexta-feira às 17h"
        assert "deadline" not in sent_bodies[0][1]
        assert "local_scheduled_time" not in sent_bodies[0][1]

        # Undated task omits due entirely.
        await gw.create_task(_conn(), TaskCreatePayload(title="Fazer compras"))
        assert "due" not in sent_bodies[1][1]

        # Partial PATCH updates completion/reopening without touching due or deadline.
        await gw.patch_task(_conn(), "task-1", TaskPatchPayload(is_completed=True))
        assert sent_bodies[2] == ("PATCH", {"status": "completed"})

        await gw.patch_task(_conn(), "task-1", TaskPatchPayload(is_completed=False))
        assert sent_bodies[3] == ("PATCH", {"status": "needsAction", "completed": None})

        await gw.patch_task(_conn(), "task-1", TaskPatchPayload(due_date=None))
        assert sent_bodies[4] == ("PATCH", {"due": None})


async def test_create_task_timeout_never_retries_post_and_raises_outcome_unknown():
    """TDD Invariant #7: dropped response on tasks.insert executes exactly 1 POST."""
    from mixi.google_integration.tasks_gateway import (
        GoogleTasksGateway,
        TaskCreateOutcomeUnknownError,
        TaskCreatePayload,
    )

    post_count = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            post_count["n"] += 1
            raise httpx.ReadTimeout("simulated dropped response", request=request)
        return httpx.Response(500)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gw = GoogleTasksGateway(client, _token)
        with pytest.raises(TaskCreateOutcomeUnknownError):
            await gw.create_task(
                _conn(),
                TaskCreatePayload(title="Pagar boleto", due_date=date(2027, 5, 7)),
            )
    assert post_count["n"] == 1


async def test_list_tasks_requests_completed_and_hidden_with_pagination_and_401():
    """TDD Invariant #9: pulls always include showCompleted=true&showHidden=true."""
    from mixi.google_integration.auth_service import GoogleReauthRequiredError
    from mixi.google_integration.tasks_gateway import GoogleTasksGateway

    seen_params: list[dict[str, str]] = []
    unauth = {"flag": False}

    def handler(request: httpx.Request) -> httpx.Response:
        seen_params.append(dict(request.url.params))
        if unauth["flag"]:
            return httpx.Response(401)
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": "t-done",
                        "etag": '"e1"',
                        "title": "Fazer compras",
                        "due": "2027-05-07T00:00:00.000Z",
                        "status": "completed",
                        "hidden": True,
                        "updated": "2027-05-07T18:00:00.000Z",
                    }
                ],
                "nextPageToken": "tok-2",
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gw = GoogleTasksGateway(client, _token)
        res = await gw.list_tasks(
            _conn(),
            updated_min=datetime(2027, 5, 7, 12, 0, tzinfo=UTC),
        )
        assert seen_params[0]["showCompleted"] == "true"
        assert seen_params[0]["showHidden"] == "true"
        assert seen_params[0]["updatedMin"] == "2027-05-07T12:00:00Z"
        assert res.next_page_token == "tok-2"
        assert len(res.tasks) == 1
        assert res.tasks[0].due_date == date(2027, 5, 7)
        assert res.tasks[0].is_completed is True
        assert res.tasks[0].hidden is True

        unauth["flag"] = True
        with pytest.raises(GoogleReauthRequiredError):
            await gw.list_tasks(_conn())


async def test_reconcile_ambiguous_create_is_read_only_and_nfc_accent_sensitive():
    from mixi.google_integration.tasks_gateway import (
        AmbiguousTaskCreateItem,
        GoogleTasksGateway,
    )

    methods: list[str] = []
    seen_params: list[dict[str, str]] = []
    dataset = {"pages": []}

    def handler(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)
        seen_params.append(dict(request.url.params))
        page_token = request.url.params.get("pageToken", "")
        idx = int(page_token) if page_token else 0
        return httpx.Response(200, json=dataset["pages"][idx])

    confirmed_at = datetime(2027, 5, 7, 15, 0, tzinfo=UTC)
    item = AmbiguousTaskCreateItem(
        title="Visitar Joa\u0303o e Avó",  # decomposed ã + composed ó
        due_date=date(2027, 5, 8),
        is_completed=False,
        confirmed_at=confirmed_at,
        already_linked_external_ids=frozenset({"already-linked-id"}),
    )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gw = GoogleTasksGateway(client, _token)

        # Case 1: single valid match on page 2 after excluding already-linked and accent mismatch ("Avô").
        dataset["pages"] = [
            {
                "items": [
                    {
                        "id": "already-linked-id",
                        "title": "Visitar João e Avó",
                        "due": "2027-05-08T00:00:00.000Z",
                        "status": "needsAction",
                    },
                    {
                        "id": "accent-mismatch",
                        "title": "Visitar João e Avô",
                        "due": "2027-05-08T00:00:00.000Z",
                        "status": "needsAction",
                    },
                ],
                "nextPageToken": "1",
            },
            {
                "items": [
                    {
                        "id": "real-match-id",
                        "title": "Visitar João e Avó",
                        "due": "2027-05-08T00:00:00.000Z",
                        "status": "needsAction",
                    }
                ]
            },
        ]
        out_matched = await gw.reconcile_ambiguous_create(_conn(), item, clock_skew_seconds=300)
        assert out_matched.status == "matched"
        assert out_matched.matched_task is not None
        assert out_matched.matched_task.external_id == "real-match-id"
        assert out_matched.pages_scanned == 2
        assert seen_params[0]["showCompleted"] == "true"
        assert seen_params[0]["showHidden"] == "true"
        assert seen_params[0]["updatedMin"] == "2027-05-07T14:55:00Z"

        # Case 2: multiple matches -> ambiguous.
        dataset["pages"] = [
            {
                "items": [
                    {
                        "id": "dup-1",
                        "title": "Visitar João e Avó",
                        "due": "2027-05-08T00:00:00.000Z",
                        "status": "needsAction",
                    },
                    {
                        "id": "dup-2",
                        "title": "Visitar João e Avó",
                        "due": "2027-05-08T00:00:00.000Z",
                        "status": "needsAction",
                    },
                ]
            }
        ]
        out_ambig = await gw.reconcile_ambiguous_create(_conn(), item)
        assert out_ambig.status == "ambiguous"
        assert out_ambig.candidate_external_ids == ["dup-1", "dup-2"]

        # Case 3: page cap reached with 0 matches -> unresolved & truncated.
        dataset["pages"] = [
            {"items": [], "nextPageToken": "1"},
            {"items": [], "nextPageToken": "2"},
        ]
        out_trunc = await gw.reconcile_ambiguous_create(_conn(), item, max_pages=1)
        assert out_trunc.status == "unresolved"
        assert out_trunc.truncated is True

    assert set(methods) == {"GET"}


@pytest.mark.parametrize("status", [200, 204, 408, 500, 501, 503])
async def test_inconclusive_insert_is_never_retryable(status):
    from mixi.google_integration.tasks_gateway import (
        GoogleTasksGateway,
        TaskCreateOutcomeUnknownError,
        TaskCreatePayload,
    )

    methods = []

    def handler(request):
        methods.append(request.method)
        return httpx.Response(status, json={"id": " "})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(TaskCreateOutcomeUnknownError):
            await GoogleTasksGateway(client, _token).create_task(_conn(), TaskCreatePayload(title="A"))
    assert methods == ["POST"]


async def test_reconcile_requires_notes_completion_and_complete_pages():
    from mixi.google_integration.tasks_gateway import (
        AmbiguousTaskCreateItem,
        GoogleTasksGateway,
        GoogleUpstreamError,
    )

    item = AmbiguousTaskCreateItem(
        title="Avó",
        notes="Cafe\u0301",
        confirmed_at=datetime(2027, 2, 1, tzinfo=UTC),
    )
    task = {"id": "one", "title": "Avó", "notes": "Café", "status": "needsAction"}
    page = {
        "items": [
            dict(task, id="two", notes="Cafe"),
            dict(task, id="three", status="completed"),
            dict(task, id="old", updated="2026-01-01T00:00:00Z"),
            task,
        ]
    }

    def handler(request):
        assert request.method == "GET"
        return httpx.Response(200, json=page)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gw = GoogleTasksGateway(client, _token)
        result = await gw.reconcile_ambiguous_create(_conn(), item)
        assert result.status == "matched" and result.candidate_external_ids == ["one"]
        page["nextPageToken"] = "more"
        result = await gw.reconcile_ambiguous_create(_conn(), item, max_pages=1)
        assert result.truncated and result.matched_task is None
        for kwargs in ({"max_pages": 0}, {"clock_skew_seconds": -1}):
            with pytest.raises(ValueError):
                await gw.reconcile_ambiguous_create(_conn(), item, **kwargs)
        for page in (
            {"items": [task], "nextPageToken": 7},
            {"items": [dict(task, due="bad")]},
            {"items": [task, "bad"]},
            [],
        ):
            with pytest.raises(GoogleUpstreamError):
                await gw.reconcile_ambiguous_create(_conn(), item)


def test_due_accepts_offset_dates_and_rejects_invalid_times():
    from mixi.google_integration.tasks_gateway import parse_google_task_due

    for offset in ("-03:00", "+14:00", "-04:00"):
        assert parse_google_task_due("2027-03-14T00:00:00" + offset) == date(2027, 3, 14)
    assert parse_google_task_due("2027-03-14Tinvalid") is None


async def test_task_patch_validates_identity_and_writes_surface_reauth():
    from mixi.google_integration.auth_service import GoogleReauthRequiredError, GoogleUpstreamError
    from mixi.google_integration.tasks_gateway import GoogleTasksGateway, TaskCreatePayload, TaskPatchPayload

    def handler(request):
        return httpx.Response(status, json={"id": "other"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gw = GoogleTasksGateway(client, _token)
        status = 200
        with pytest.raises(GoogleUpstreamError):
            await gw.patch_task(_conn(), "one", TaskPatchPayload(notes=None))
        status = 401
        with pytest.raises(GoogleReauthRequiredError):
            await gw.patch_task(_conn(), "one", TaskPatchPayload(notes=None))
        with pytest.raises(GoogleReauthRequiredError):
            await gw.create_task(_conn(), TaskCreatePayload(title="A"))
