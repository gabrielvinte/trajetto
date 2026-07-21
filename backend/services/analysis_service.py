from typing import Any, Dict
from backend.services.social_connectors import collect_social_data
from backend.services.openai_service import analyze_with_openai
from backend.services.impact_service import calculate_impact


def run_analysis(student_info: Dict[str, Any]) -> Dict[str, Any]:
    networks = student_info.get("social_networks", []) or []
    urls = student_info.get("network_urls", {}) or {}
    raw_data = collect_social_data(networks, urls)
    ai_result = analyze_with_openai(student_info, raw_data)
    final_result = calculate_impact(ai_result, raw_data, student_info)
    return {
        "student_data": student_info,
        "raw_data": raw_data,
        "extracted_content": final_result,
    }
