"""Tools that change something. Each one only PROPOSES: it validates the model's
arguments and stores a pending action. `execute` runs later, from the approve
endpoint, using the stored arguments -- never from inside the agent loop."""

import asyncio
import re
import uuid
from datetime import datetime

from app.services.actions import formats, store
from app.services.agent.tools import (
    Tool,
    ToolContext,
    ToolError,
    ToolResult,
    _require_str,
)

MAX_PENDING = 20
MAX_NOTES = 200
_EMAIL = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")


def _optional_str(args: dict, key: str, limit: int) -> str:
    value = args.get(key)
    return value.strip()[:limit] if isinstance(value, str) else ""


def _one_line(value: str) -> str:
    return " ".join(value.split())


class ActionTool(Tool):
    requires_approval = True

    def validate(self, args: dict) -> dict:
        """Returns only the known, cleaned arguments (raises ToolError)."""
        raise NotImplementedError

    def summarize(self, args: dict) -> str:
        raise NotImplementedError

    def execute(self, args: dict, user_id: str) -> dict:
        """Does the approved action and returns a JSON result."""
        raise NotImplementedError

    async def run(self, args: dict, ctx: ToolContext) -> ToolResult:
        return await self.propose(self.validate(args), ctx)

    async def propose(self, clean: dict, ctx: ToolContext) -> ToolResult:
        """Stores already-validated arguments as a pending action."""
        summary = self.summarize(clean)
        if await asyncio.to_thread(store.count_pending, ctx.user_id) >= MAX_PENDING:
            raise ToolError("Too many actions are already waiting for approval.")
        row = await asyncio.to_thread(
            store.create_action,
            {
                "user_id": ctx.user_id,
                "conversation_id": ctx.conversation_id,
                "tool": self.name,
                "args": clean,
                "summary": summary,
                "after_untrusted": ctx.after_untrusted,
            },
        )
        return ToolResult(
            text=(
                f"PREPARED, NOT DONE: {summary}. It waits for the user to press "
                "Approve. Tell them that; do not say it has been done."
            ),
            action={
                "id": row["id"],
                "tool": self.name,
                "args": clean,
                "summary": summary,
                "status": "pending",
                "after_untrusted": ctx.after_untrusted,
            },
        )


class SaveNoteTool(ActionTool):
    name = "save_note"
    description = "Save a note for the user (needs their approval)."
    args_help = '{"title": "<short title>", "content": "<the note>"}'

    def validate(self, args):
        return {
            "title": _one_line(_require_str(args, "title", 120)),
            "content": _require_str(args, "content", 5000),
        }

    def summarize(self, args):
        return f'Save a note titled "{args["title"]}"'

    def execute(self, args, user_id):
        if store.count_notes(user_id) >= MAX_NOTES:
            raise ToolError("You have reached the note limit.")
        note = store.insert_note(user_id, args["title"], args["content"])
        return {"note_id": note["id"]}


class DeleteNoteTool(ActionTool):
    name = "delete_note"
    description = "Delete one note; get its id with list_notes first (needs approval)."
    args_help = '{"note_id": "<id from list_notes>", "title": "<its title>"}'

    def validate(self, args):
        note_id = _require_str(args, "note_id", 40)
        try:
            note_id = str(uuid.UUID(note_id))
        except ValueError:
            raise ToolError('"note_id" must be an id from list_notes.') from None
        return {"note_id": note_id}

    async def run(self, args, ctx):
        # The card must show the REAL title, not whatever the model claims.
        clean = self.validate(args)
        notes = await asyncio.to_thread(store.list_notes, ctx.user_id, MAX_NOTES)
        match = next((n for n in notes if n["id"] == clean["note_id"]), None)
        if match is None:
            raise ToolError("No note has that id.")
        return await self.propose({**clean, "title": match["title"]}, ctx)

    def summarize(self, args):
        return f'Delete the note "{args.get("title", args["note_id"])}"'

    def execute(self, args, user_id):
        if not store.delete_note(user_id, args["note_id"]):
            raise ToolError("That note no longer exists.")
        return {"deleted": args["note_id"]}


class CalendarEventTool(ActionTool):
    name = "create_calendar_event"
    description = (
        "Prepare a calendar event file (.ics) the user can add to their calendar "
        "(needs approval)."
    )
    args_help = (
        '{"title": "...", "start": "2027-01-31T14:00", "duration_minutes": 60, '
        '"description": "...", "location": "..."}'
    )

    def validate(self, args):
        raw = _require_str(args, "start", 40)
        try:
            start = datetime.fromisoformat(raw)
        except ValueError:
            raise ToolError(
                '"start" must be an ISO date-time, e.g. 2027-01-31T14:00.'
            ) from None
        if not 2000 <= start.year <= 2100:
            raise ToolError('"start" has an implausible year.')
        duration = args.get("duration_minutes", 60)
        if not isinstance(duration, int) or not 5 <= duration <= 24 * 60:
            raise ToolError('"duration_minutes" must be a whole number, 5 to 1440.')
        return {
            "title": _one_line(_require_str(args, "title", 150)),
            "start": start.isoformat(),
            "duration_minutes": duration,
            "description": _optional_str(args, "description", 2000),
            "location": _one_line(_optional_str(args, "location", 200)),
        }

    def summarize(self, args):
        when = args["start"].replace("T", " ")[:16]
        return f'Create the event "{args["title"]}" on {when}'

    def execute(self, args, user_id):
        content = formats.build_ics(
            args["title"],
            datetime.fromisoformat(args["start"]),
            args["duration_minutes"],
            args["description"],
            args["location"],
        )
        return {
            "filename": "event.ics",
            "media_type": "text/calendar",
            "content": content,
        }


class DraftEmailTool(ActionTool):
    name = "draft_email"
    description = (
        "Prepare an email draft for the user to review and send themselves "
        "(needs approval; nothing is ever sent by you)."
    )
    args_help = '{"to": "name@example.com", "subject": "...", "body": "..."}'

    def validate(self, args):
        to = _require_str(args, "to", 254)
        if not _EMAIL.match(to):
            raise ToolError('"to" must be one email address.')
        return {
            "to": to,
            "subject": _one_line(_require_str(args, "subject", 200)),
            "body": _require_str(args, "body", 5000),
        }

    def summarize(self, args):
        return f'Draft an email to {args["to"]}: "{args["subject"]}"'

    def execute(self, args, user_id):
        content = formats.build_eml(args["to"], args["subject"], args["body"])
        return {
            "filename": "draft.eml",
            "media_type": "message/rfc822",
            "content": content,
        }


class ListNotesTool(Tool):
    name = "list_notes"
    description = "List the user's saved notes (with ids)."
    args_help = "{}"

    async def run(self, args: dict, ctx: ToolContext) -> ToolResult:
        notes = await asyncio.to_thread(store.list_notes, ctx.user_id, 20)
        if not notes:
            return ToolResult(text="The user has no saved notes.")
        return ToolResult(
            text="\n".join(
                f"- id={n['id']} | {n['title']}: {_one_line(n['content'])[:150]}"
                for n in notes
            )
        )


def action_tools() -> dict[str, Tool]:
    tools = [
        ListNotesTool(),
        SaveNoteTool(),
        DeleteNoteTool(),
        CalendarEventTool(),
        DraftEmailTool(),
    ]
    return {tool.name: tool for tool in tools}
