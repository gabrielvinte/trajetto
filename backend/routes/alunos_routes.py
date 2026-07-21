from flask import Blueprint, jsonify, request
from backend.services.aluno_service import list_egressos, get_egresso, save_egresso, delete_egresso

alunos_bp = Blueprint("alunos", __name__)


@alunos_bp.get("/students")
def get_students():
    try:
        students = list_egressos()
        return jsonify({"success": True, "students": students, "total": len(students), "egressos": students}), 200
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc), "students": [], "total": 0}), 500


@alunos_bp.get("/students/<record_id>")
def get_student(record_id: str):
    student = get_egresso(record_id)
    if not student:
        return jsonify({"success": False, "message": "Egresso não encontrado"}), 404
    return jsonify({"success": True, "student": student, "egresso": student}), 200


@alunos_bp.delete("/students/<record_id>")
def delete_student(record_id: str):
    delete_egresso(record_id)
    return jsonify({"success": True}), 200


@alunos_bp.post("/save")
def save_student():
    try:
        data = request.get_json(silent=True) or {}
        record = save_egresso(data)
        return jsonify({"success": True, "message": "Egresso salvo com sucesso", "student": record}), 200
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc)}), 500
