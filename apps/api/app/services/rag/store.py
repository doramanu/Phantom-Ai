"""Database access for documents and chunks (service-role client, so every
function that touches user data takes and filters on user_id)."""

from datetime import UTC, datetime, timedelta

from app.core.supabase_client import supabase_admin
from app.services.rag.chunking import Chunk

INSERT_BATCH = 100
# An upload this old died with its server. (Guides of a project are fetched again.)
STUCK_AFTER = timedelta(minutes=15)
STOPPED = "Saving stopped early. Delete it and upload the file again."


def count_documents(user_id: str) -> int:
    result = (
        supabase_admin.table("documents")
        .select("id", count="exact")
        .eq("user_id", user_id)
        .execute()
    )
    return result.count or 0


def create_document(
    user_id: str, filename: str, content_type: str | None, size_bytes: int
) -> dict:
    result = (
        supabase_admin.table("documents")
        .insert(
            {
                "user_id": user_id,
                "filename": filename,
                "content_type": content_type,
                "size_bytes": size_bytes,
            }
        )
        .execute()
    )
    return result.data[0]


def update_document(document_id: str, **fields) -> None:
    supabase_admin.table("documents").update(fields).eq("id", document_id).execute()


def list_documents(user_id: str) -> list[dict]:
    result = (
        supabase_admin.table("documents")
        .select(
            "id, filename, size_bytes, status, error, chunk_count, created_at, "
            "current_version, project_guides(document_id)"
        )
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .execute()
    )
    limit = datetime.now(UTC) - STUCK_AFTER
    for row in result.data:
        from_project = row.pop("project_guides", None)
        if row["status"] == "processing" and not from_project:
            if datetime.fromisoformat(row["created_at"]) < limit:
                row |= {"status": "failed", "error": STOPPED}
    return result.data


def delete_document(document_id: str, user_id: str) -> bool:
    """Deletes the document (chunks cascade). False if it isn't this user's."""
    result = (
        supabase_admin.table("documents")
        .delete()
        .eq("id", document_id)
        .eq("user_id", user_id)
        .execute()
    )
    return bool(result.data)


def insert_chunks(
    document_id: str,
    user_id: str,
    chunks: list[Chunk],
    embeddings: list[list[float]],
    version: int = 1,
) -> None:
    rows = [
        {
            "document_id": document_id,
            "user_id": user_id,
            "version": version,
            "chunk_index": chunk.index,
            "page": chunk.page,
            "content": chunk.content,
            "embedding": embedding,
        }
        for chunk, embedding in zip(chunks, embeddings, strict=True)
    ]
    for start in range(0, len(rows), INSERT_BATCH):
        supabase_admin.table("document_chunks").insert(
            rows[start : start + INSERT_BATCH]
        ).execute()


def delete_chunks(document_id: str, version: int) -> None:
    (
        supabase_admin.table("document_chunks")
        .delete()
        .eq("document_id", document_id)
        .eq("version", version)
        .execute()
    )


def delete_chunks_before(document_id: str, version: int) -> None:
    (
        supabase_admin.table("document_chunks")
        .delete()
        .eq("document_id", document_id)
        .lt("version", version)
        .execute()
    )


def search_vector(
    user_id: str,
    embedding: list[float],
    limit: int,
    document_ids: list[str] | None = None,
) -> list[dict]:
    return (
        supabase_admin.rpc(
            "match_chunks_vector",
            {
                "query_embedding": embedding,
                "p_user_id": user_id,
                "match_count": limit,
                "p_document_ids": document_ids,
            },
        )
        .execute()
        .data
    )


def search_keyword(
    user_id: str,
    query: str,
    limit: int,
    document_ids: list[str] | None = None,
) -> list[dict]:
    return (
        supabase_admin.rpc(
            "match_chunks_keyword",
            {
                "query_text": query,
                "p_user_id": user_id,
                "match_count": limit,
                "p_document_ids": document_ids,
            },
        )
        .execute()
        .data
    )
