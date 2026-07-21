from typing import Optional
from config import settings

_supabase = None


def get_supabase_client():
    global _supabase
    if not settings.supabase_enabled:
        return None
    if _supabase is None:
        from supabase import create_client
        _supabase = create_client(settings.supabase_url, settings.supabase_key)
    return _supabase
