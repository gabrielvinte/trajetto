import json
import logging
import os
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from filelock import FileLock

from config import settings

logger = logging.getLogger(__name__)
_supabase = None

SUMMARY_CONTENT_FIELDS = (
    "nome",
    "cargo_atual",
    "empresa_atual",
    "area_atuacao",
    "situacao_profissional_atual",
    "situacao_continuidade_academica",
    "classificacao_relacao_formacao",
    "atuacao_atual_relacao_formacao",
    "momento_insercao_profissional",
    "tipo_organizacao_atual",
)


def get_supabase_client():
    global _supabase
    if not settings.supabase_enabled:
        return None
    if _supabase is None:
        from supabase import create_client
        from supabase.client import ClientOptions

        _supabase = create_client(
            settings.supabase_url,
            settings.supabase_key,
            options=ClientOptions(
                postgrest_client_timeout=10, storage_client_timeout=10, schema="public"
            ),
        )
    return _supabase


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


class AlunoRepository:
    """Salva primeiro no arquivo local e sincroniza com o Supabase quando disponível."""

    def __init__(self, local_path: Path | None = None):
        self._cache = None
        self._cache_until = 0.0
        self.table_name = settings.supabase_table_alunos
        self.local_path = local_path or settings.local_storage_path
        self.local_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = FileLock(str(self.local_path) + ".lock", timeout=15)
        # A mesma transação inclui a escrita remota e a confirmação local. Sem este
        # bloqueio, uma sincronização atrasada pode desfazer uma edição ou exclusão.
        self._mutation_lock = FileLock(str(self.local_path) + ".mutation.lock", timeout=120)
        with self._lock:
            if not self.local_path.exists():
                self.local_path.write_text("[]", encoding="utf-8")

    @property
    def using_supabase(self) -> bool:
        return settings.supabase_enabled

    def _read_local(self) -> list[dict[str, Any]]:
        message = "Não foi possível abrir os registros salvos."
        try:
            with self._lock:
                data = json.loads(self.local_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            logger.exception("Não foi possível ler os registros locais.")
            raise RuntimeError(message) from exc
        if not isinstance(data, list) or any(not isinstance(item, dict) for item in data):
            logger.error("Formato inválido nos registros locais.")
            raise RuntimeError(message)
        return data

    def _write_local(self, records: list[dict[str, Any]]) -> None:
        with self._lock:
            temporary = self.local_path.with_suffix(".json.tmp")
            with temporary.open("w", encoding="utf-8") as output:
                json.dump(records, output, ensure_ascii=False, indent=2)
                output.flush()
                os.fsync(output.fileno())
            temporary.replace(self.local_path)
            self.invalidate_cache()

    def invalidate_cache(self) -> None:
        self._cache = None
        self._cache_until = 0.0

    def _upsert_local(self, record: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            records = self._read_local()
            record = dict(record)
            incoming_id = str(record.get("id") or "")
            remote_id = str(record.get("remote_id") or "")
            self._check_identity(records, incoming_id, remote_id)
            matches = []
            if incoming_id or remote_id:
                matches = [
                    index
                    for index, item in enumerate(records)
                    if (
                        incoming_id
                        and incoming_id
                        in {str(item.get("id") or ""), str(item.get("remote_id") or "")}
                    )
                    or (remote_id and remote_id == str(item.get("remote_id") or ""))
                ]
            else:
                email = str(record.get("student_email") or "").strip().casefold()
                if email:
                    matches = [
                        index
                        for index, item in enumerate(records)
                        if (
                            str(item.get("student_email") or "").strip().casefold() == email
                            and str(item.get("course") or "").strip().casefold()
                            == str(record.get("course") or "").strip().casefold()
                            and str(item.get("graduation_year") or "")
                            == str(record.get("graduation_year") or "")
                        )
                    ]
            # Homônimos ou correspondências ambíguas nunca são sobrescritos pelo nome.
            if len(matches) == 1:
                previous = records[matches[0]]
                record["id"] = previous.get("id") or str(uuid.uuid4())
                record["remote_id"] = previous.get("remote_id") or record.get("remote_id")
                record["saved_at"] = previous.get("saved_at") or record.get("saved_at") or now_iso()
                records[matches[0]] = record
            else:
                if self.using_supabase and incoming_id.isdecimal():
                    record["remote_id"] = record.get("remote_id") or incoming_id
                    record["id"] = str(uuid.uuid4())
                else:
                    record.setdefault("id", str(uuid.uuid4()))
                record.setdefault("saved_at", now_iso())
                records.append(record)
            self._write_local(records)
            return record

    @staticmethod
    def _check_identity(records: list[dict[str, Any]], incoming_id: str, remote_id: str) -> None:
        if not incoming_id or not remote_id:
            return
        for previous in records:
            local_id = str(previous.get("id") or "")
            stored_remote_id = str(previous.get("remote_id") or "")
            if incoming_id in {local_id, stored_remote_id}:
                if stored_remote_id and remote_id != stored_remote_id:
                    raise ValueError(
                        "Os identificadores informados pertencem a registros diferentes."
                    )
            elif remote_id and remote_id == stored_remote_id:
                raise ValueError("Os identificadores informados pertencem a registros diferentes.")

    def _supabase_payload(self, record: dict[str, Any]) -> dict[str, Any]:
        allowed_columns = {
            "student_name",
            "student_email",
            "graduation_year",
            "course",
            "extracted_content",
            "networks",
            "network_urls",
            "saved_at",
        }
        if settings.supabase_store_raw_data:
            allowed_columns.add("raw_data")
        return {key: value for key, value in record.items() if key in allowed_columns}

    def _upsert_supabase(self, record: dict[str, Any]) -> dict[str, Any]:
        db = get_supabase_client()
        if db is None:
            raise RuntimeError("Supabase não configurado")

        existing_id = None
        incoming_id = record.get("remote_id")
        if incoming_id:
            by_id = db.table(self.table_name).select("id").eq("id", incoming_id).execute()
            if not by_id.data:
                raise RuntimeError("O registro compartilhado não foi encontrado para atualização.")
            existing_id = by_id.data[0]["id"]
        else:
            email = str(record.get("student_email") or "").strip().lower()
            if email:
                query = db.table(self.table_name).select("id").eq("student_email", email)
                for field in ("course", "graduation_year"):
                    value = record.get(field)
                    query = (
                        query.is_(field, "null") if value in (None, "") else query.eq(field, value)
                    )
                matches = query.limit(2).execute().data or []
                if len(matches) == 1:
                    existing_id = matches[0]["id"]

        payload = self._supabase_payload(record)

        if existing_id is not None:
            saved = db.table(self.table_name).update(payload).eq("id", existing_id).execute()
            rows = saved.data or []
        else:
            inserted = db.table(self.table_name).insert(payload).execute()
            rows = inserted.data or []

        # Ausência de confirmação não equivale a sincronização concluída.
        # O relatório permanece local até que a base devolva uma identidade válida.
        if (
            len(rows) != 1
            or not isinstance(rows[0], dict)
            or rows[0].get("id") in (None, "")
            or (existing_id is not None and str(rows[0]["id"]) != str(existing_id))
        ):
            raise RuntimeError("A base compartilhada não confirmou o salvamento do registro.")
        remote = rows[0]
        return remote

    def _read_remote(self, *, summary: bool = False) -> list[dict[str, Any]]:
        db = get_supabase_client()
        if db is None:
            raise RuntimeError("A conexão com a base não está configurada.")
        fields = SUMMARY_CONTENT_FIELDS
        columns = "*"
        if summary:
            columns = "id,student_name,student_email,graduation_year,course,saved_at," + ",".join(
                f"{field}:extracted_content->>{field}" for field in fields
            )
        records = []
        offset = 0
        while True:
            result = (
                db.table(self.table_name)
                .select(columns, count="exact")
                .order("saved_at", desc=True)
                .order("id")
                .range(offset, offset + 999)
                .execute()
            )
            batch = result.data or []
            if not batch:
                if getattr(result, "count", None) is not None and offset < result.count:
                    raise RuntimeError("A consulta à base foi interrompida antes de terminar.")
                break
            records.extend(batch)
            offset += len(batch)
            count = getattr(result, "count", None)
            if count is not None and offset >= count:
                break
            if count is None and len(batch) < 1000:
                break
        if summary:
            records = [
                {
                    **{key: value for key, value in row.items() if key not in fields},
                    "extracted_content": {
                        field: row.get(field) for field in fields if row.get(field) is not None
                    },
                }
                for row in records
            ]
        return records

    def list_all(self) -> list[dict[str, Any]]:
        if self.using_supabase:
            try:
                return self._read_remote()
            except Exception:
                logger.exception(
                    "Não foi possível consultar a base compartilhada; usando a cópia local."
                )
        return sorted(self._read_local(), key=lambda r: str(r.get("saved_at") or ""), reverse=True)

    def dataset(self) -> dict[str, Any]:
        """Mantém apenas o índice de consulta em memória; relatórios completos são abertos por registro."""
        stamp = self.local_path.stat().st_mtime_ns
        cached = self._cache
        if cached and time.monotonic() < self._cache_until and cached["local_stamp"] == stamp:
            return cached
        warning = None
        source = "local"
        if self.using_supabase:
            try:
                records = self._read_remote(summary=True)
                source = "supabase"
                pending = sum(
                    1
                    for item in self._read_local()
                    if item.get("storage_status") in {"local", "local-fallback"}
                )
                if pending:
                    warning = (
                        f"Há {pending} registro(s) salvos neste computador com sincronização pendente. "
                        "Os totais exibidos consideram apenas a base compartilhada."
                    )
            except Exception:
                logger.exception("Base compartilhada indisponível durante a consulta.")
                records = self._read_local()
                source = "local-fallback"
                warning = (
                    "A base compartilhada está indisponível. Exibindo a cópia salva neste computador; "
                    "ela pode não conter os registros mais recentes."
                )
        else:
            records = self._read_local()
        fields = SUMMARY_CONTENT_FIELDS
        index = []
        for record in records:
            content = record.get("extracted_content") or {}
            index.append(
                {
                    **{
                        key: record.get(key)
                        for key in (
                            "id",
                            "student_name",
                            "student_email",
                            "course",
                            "graduation_year",
                            "saved_at",
                            "updated_at",
                        )
                    },
                    "extracted_content": {
                        key: content.get(key) for key in fields if key in content
                    },
                }
            )
        index.sort(
            key=lambda row: (str(row.get("saved_at") or ""), str(row.get("id") or "")), reverse=True
        )
        cached = {
            "records": index,
            "storage_status": source,
            "warning": warning,
            "local_stamp": stamp,
        }
        self._cache = cached
        self._cache_until = time.monotonic() + 30
        return cached

    def get_by_id(self, record_id: str) -> dict[str, Any] | None:
        local_error = None
        try:
            local_records = self._read_local()
        except RuntimeError as exc:
            if not self.using_supabase:
                raise
            local_error = exc
            local_records = []
        local = next(
            (
                record
                for record in local_records
                if str(record.get("id")) == str(record_id)
                or str(record.get("remote_id")) == str(record_id)
            ),
            None,
        )
        if (
            local
            and str(local.get("id")) == str(record_id)
            and local.get("storage_status") != "supabase"
        ):
            return local
        if self.using_supabase:
            try:
                db = get_supabase_client()
                remote_id = (local or {}).get("remote_id") or record_id
                res = db.table(self.table_name).select("*").eq("id", remote_id).execute()
                if res.data:
                    remote = res.data[0]
                    # A base compartilhada pode não guardar o material das fontes. Só
                    # devolvemos a cópia local quando pertence à mesma versão do relatório.
                    if (
                        not remote.get("raw_data")
                        and local
                        and local.get("storage_status") == "supabase"
                        and str(local.get("remote_id")) == str(remote["id"])
                        and local.get("extracted_content") == remote.get("extracted_content")
                        and local.get("network_urls") == remote.get("network_urls")
                    ):
                        remote = {**remote, "raw_data": local.get("raw_data") or {}}
                    return {**remote, "remote_id": remote["id"]}
            except Exception as exc:
                logger.warning(
                    "Supabase indisponível ao consultar; tentando local (%s).", type(exc).__name__
                )

        if local_error:
            raise local_error
        return local

    def upsert_by_name(self, record: dict[str, Any]) -> dict[str, Any]:
        with self._mutation_lock:
            return self._upsert_transaction(record)

    def _upsert_transaction(self, record: dict[str, Any]) -> dict[str, Any]:
        student_name = str(record.get("student_name") or "").strip()
        if not student_name:
            raise ValueError("Nome do egresso é obrigatório")

        record = dict(record)
        record.setdefault("saved_at", now_iso())
        record["updated_at"] = now_iso()
        record["storage_status"] = "local"
        record["sync_error"] = None

        local_record = self._upsert_local(record)

        # Uma falha remota não deve impedir o salvamento local.
        if self.using_supabase:
            try:
                remote = self._upsert_supabase(local_record)
                remote_id = remote.get("id") if isinstance(remote, dict) else None

                local_record["remote_id"] = remote_id
                if (
                    settings.supabase_store_raw_data
                    and "raw_data" in local_record
                    and (remote.get("raw_data") != local_record["raw_data"])
                ):
                    raise RuntimeError("A base compartilhada não confirmou os dados das fontes.")
                local_record["storage_status"] = "supabase"
                local_record["sync_error"] = None
                local_record = self._upsert_local(local_record)

                # Mantém os campos locais completos e apenas acrescenta metadados remotos.
                result = dict(local_record)
                result["remote_record"] = {
                    key: value for key, value in remote.items() if key != "raw_data"
                }
                return result
            except Exception as exc:
                logger.warning(
                    "Falha ao sincronizar com Supabase; registro preservado localmente (%s).",
                    type(exc).__name__,
                )
                local_record["storage_status"] = "local-fallback"
                local_record["sync_error"] = (
                    "A sincronização com a base compartilhada está pendente."
                )
                return self._upsert_local(local_record)

        return local_record

    def delete(self, record_id: str) -> bool:
        with self._mutation_lock:
            return self._delete_transaction(record_id)

    def _delete_transaction(self, record_id: str) -> bool:
        with self._lock:
            records = self._read_local()
            local_matches = [
                item
                for item in records
                if str(item.get("id")) == str(record_id)
                or str(item.get("remote_id")) == str(record_id)
            ]
            local = local_matches[0] if local_matches else None
            remote_id = (local or {}).get("remote_id")
            local_only = bool(
                local
                and not remote_id
                and local.get("storage_status") in {"local", "local-fallback"}
            )
            deleted_remote = False
            if self.using_supabase and not local_only:
                try:
                    db = get_supabase_client()
                    target_id = remote_id or record_id
                    result = db.table(self.table_name).delete().eq("id", target_id).execute()
                    removed = result.data or []
                    if not removed and not local_matches:
                        return False
                    if (
                        len(removed) != 1
                        or not isinstance(removed[0], dict)
                        or str(removed[0].get("id")) != str(target_id)
                    ):
                        raise RuntimeError("A base compartilhada não confirmou a exclusão.")
                    deleted_remote = True
                except Exception as exc:
                    logger.exception("Não foi possível excluir o registro compartilhado.")
                    raise RuntimeError(
                        "Não foi possível excluir o registro da base compartilhada. "
                        "A cópia local foi mantida. Tente novamente quando a conexão estiver disponível."
                    ) from exc
            targets = {str(item.get("id")) for item in local_matches}
            remaining = [item for item in records if str(item.get("id")) not in targets]
            if len(remaining) != len(records):
                self._write_local(remaining)
            if deleted_remote or targets:
                self.invalidate_cache()
            return bool(deleted_remote or targets)


aluno_repository = AlunoRepository()
