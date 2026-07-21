import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import settings
from backend.repositories.supabase_client import get_supabase_client


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class AlunoRepository:
    """Repositório híbrido.

    Em produção, usa Supabase quando SUPABASE_URL e SUPABASE_KEY estiverem definidos.
    Em desenvolvimento, usa data/alunos_local.json para evitar travar a tela por falta de .env.
    """

    def __init__(self):
        self.table_name = settings.supabase_table_alunos
        self.local_path: Path = settings.local_storage_path
        self.local_path.parent.mkdir(exist_ok=True)
        if not self.local_path.exists():
            self.local_path.write_text("[]", encoding="utf-8")

    @property
    def using_supabase(self) -> bool:
        return settings.supabase_enabled

    def _read_local(self) -> List[Dict[str, Any]]:
        try:
            return json.loads(self.local_path.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _write_local(self, records: List[Dict[str, Any]]) -> None:
        self.local_path.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")

    def _supabase_payload(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """Mantém compatibilidade com a tabela original `alunos`.

        A tabela que você já usava no projeto anterior normalmente tem estas colunas:
        student_name, student_email, graduation_year, course, extracted_content,
        networks, network_urls e saved_at.

        Por isso, não envio raw_data, updated_at nem id no payload do Supabase.
        Esses campos continuam salvos no fallback local JSON.
        """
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
        return {key: value for key, value in record.items() if key in allowed_columns}

    def list_all(self) -> List[Dict[str, Any]]:
        if self.using_supabase:
            db = get_supabase_client()
            res = db.table(self.table_name).select("*").order("saved_at", desc=True).execute()
            return res.data or []
        records = self._read_local()
        return sorted(records, key=lambda r: r.get("saved_at", ""), reverse=True)

    def get_by_id(self, record_id: str) -> Optional[Dict[str, Any]]:
        if self.using_supabase:
            db = get_supabase_client()
            res = db.table(self.table_name).select("*").eq("id", record_id).execute()
            return (res.data or [None])[0]
        for record in self._read_local():
            if str(record.get("id")) == str(record_id):
                return record
        return None

    def upsert_by_name(self, record: Dict[str, Any]) -> Dict[str, Any]:
        student_name = str(record.get("student_name") or "").strip()
        if not student_name:
            raise ValueError("Nome do egresso é obrigatório")

        record = dict(record)
        record.setdefault("saved_at", now_iso())
        record["updated_at"] = now_iso()

        if self.using_supabase:
            db = get_supabase_client()

            existing_id = None
            incoming_id = record.get("id")

            if incoming_id:
                by_id = db.table(self.table_name).select("id").eq("id", incoming_id).execute()
                if by_id.data:
                    existing_id = by_id.data[0]["id"]

            if existing_id is None:
                by_name = db.table(self.table_name).select("id").ilike("student_name", student_name).execute()
                if by_name.data:
                    existing_id = by_name.data[0]["id"]

            payload = self._supabase_payload(record)

            if existing_id is not None:
                db.table(self.table_name).update(payload).eq("id", existing_id).execute()
                saved = db.table(self.table_name).select("*").eq("id", existing_id).execute()
                return (saved.data or [record])[0]

            # Não envia id manual no insert para não quebrar tabela com id serial/identity.
            inserted = db.table(self.table_name).insert(payload).execute()
            return (inserted.data or [record])[0]

        records = self._read_local()
        matched_index = None

        incoming_id = record.get("id")
        if incoming_id:
            for idx, item in enumerate(records):
                if str(item.get("id")) == str(incoming_id):
                    matched_index = idx
                    break

        if matched_index is None:
            for idx, item in enumerate(records):
                if str(item.get("student_name", "")).lower() == student_name.lower():
                    matched_index = idx
                    break

        if matched_index is not None:
            record["id"] = records[matched_index].get("id")
            record["saved_at"] = records[matched_index].get("saved_at", record["saved_at"])
            records[matched_index] = record
        else:
            record.setdefault("id", str(uuid.uuid4()))
            records.append(record)

        self._write_local(records)
        return record

    def delete(self, record_id: str) -> bool:
        if self.using_supabase:
            db = get_supabase_client()
            db.table(self.table_name).delete().eq("id", record_id).execute()
            return True
        records = self._read_local()
        new_records = [r for r in records if str(r.get("id")) != str(record_id)]
        self._write_local(new_records)
        return len(new_records) != len(records)


aluno_repository = AlunoRepository()
