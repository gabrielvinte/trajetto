export interface AuthUser {
  id: string | number;
  name: string;
  email: string;
  role_id: string | number;
  role_name: string;
  is_owner: boolean;
  active: boolean;
  permissions: string[];
  auth_provider: "google";
  google_connected: boolean;
}

export interface AuthSession {
  user: AuthUser | null;
  google_enabled: boolean;
  owner_configured: boolean;
  csrf_token: string;
}

export interface UserRole {
  id: string | number;
  name: string;
  permissions: string[];
  protected: boolean;
}

export interface PermissionOption {
  id: string;
  label: string;
}

export interface UsersResult {
  users: AuthUser[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface AuditEvent {
  id: string | number;
  at: string;
  actor_name: string;
  action: string;
  target: string;
}
