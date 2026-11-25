export type AppPage = "analise" | "base" | "relatorios" | "acessos" | "conta";

export interface AdditionalNetwork {
  name: string;
  url: string;
}

export interface AnalysisFormData {
  student_name: string;
  student_email: string;
  course: string;
  graduation_year: string;
  linkedin_url: string;
  lattes_url: string;
  additional_networks: AdditionalNetwork[];
}

export interface CareerHistoryItem {
  cargo?: string;
  empresa?: string;
  periodo?: string;
  duracao_aproximada?: string;
  descricao?: string;
}

export interface EducationItem {
  curso?: string;
  instituicao?: string;
  periodo?: string;
  descricao?: string;
}

export interface EvidenceItem {
  fonte?: string;
  campo?: string;
  descricao?: string;
  url?: string;
  rotulo?: string;
}

export interface FollowupEvidence {
  fonte: string;
  campo: string;
  trecho: string;
  url?: string;
  rotulo?: string;
}

export interface FollowupAnswer {
  pergunta: string;
  resposta: string;
  observacao: string;
  evidencias: FollowupEvidence[];
}

export interface ExtractedContent {
  respostas_acompanhamento?: Record<string, FollowupAnswer>;
  acompanhamento_versao?: number;
  consulta_fontes_em?: string;
  modalidade_profissional?: string;
  desenvolvimento_profissional?: string;
  registro_profissional?: string;
  situacao_pos_graduacao?: string;
  primeiro_emprego?: string;
  ano_primeiro_emprego_calculado?: number | null;
  nome?: string;
  cargo_atual?: string;
  empresa_atual?: string;
  area_atuacao?: string;
  localizacao?: string;
  situacao_profissional_atual?: string;
  curso_institucional?: string;
  formacao?: string;
  ano_formacao_institucional?: string;
  classificacao_relacao_formacao?: string;
  atuacao_atual_relacao_formacao?: string;
  momento_insercao_profissional?: string;
  resumo_trajetoria?: string;
  insercao_profissional?: string;
  regime_trabalho?: string;
  relacao_graduacao_mercado?: string;
  evidencias_relacao_formacao?: string[];
  historico_profissional?: CareerHistoryItem[];
  formacoes_detectadas?: EducationItem[];
  cursos_complementares?: string[];
  certificacoes?: string[];
  continuidade_formativa?: string;
  situacao_continuidade_academica?: "Identificada" | "Não identificada";
  conclusao_institucional?: string;
  evidencias?: EvidenceItem[];
  limitacoes?: string[];
  redes_analisadas?: string[];
  tipo_organizacao_atual?: string;
  sugestao_organizacao?: { empresa: string; tipo: string };
  [key: string]: unknown;
}

export type EmploymentStatus = "employed" | "unemployed" | "unknown";

export interface StudentRecord {
  remote_id?: string | number;
  employment_status?: EmploymentStatus;
  employment_label?: string;
  id?: string | number;
  student_name?: string;
  student_email?: string;
  graduation_year?: string | number;
  course?: string;
  networks?: string[];
  network_urls?: Record<string, string>;
  raw_data?: Record<string, unknown>;
  extracted_content?: ExtractedContent;
  created_at?: string;
  updated_at?: string;
  saved_at?: string;
  storage_status?: string;
  sync_error?: string;
}

export interface StudentInfo {
  name?: string;
  email?: string;
  graduation_year?: string;
  course?: string;
  social_networks?: string[];
  network_urls?: Record<string, string>;
}

export interface SourceDiscoveryItem {
  encontrado?: boolean;
  [key: string]: unknown;
}

export interface AnalysisStatus {
  success?: boolean;
  analysis_id?: string;
  running: boolean;
  status?:
    | "idle"
    | "queued"
    | "collecting"
    | "analyzing"
    | "completed"
    | "failed"
    | "start_failed"
    | string;
  progress?: string;
  error?: string | null;
  student_data?: StudentInfo;
  raw_data?: Record<string, unknown> | null;
  source_payload_available?: boolean;
  source_discovery?: Record<string, SourceDiscoveryItem>;
  extracted_content?: ExtractedContent | null;
  created_at?: string;
  updated_at?: string;
}

export interface AnalysisStartResponse {
  success: boolean;
  message?: string;
  analysis_id: string;
  student?: string;
}

export interface SaveResponse {
  success: boolean;
  message?: string;
  storage_status?: "supabase" | "local-fallback" | "local" | string;
  sync_error?: string | null;
  student?: StudentRecord;
}

export interface ReportCount<T extends string> {
  count: number;
  [key: string]: string | number;
}

export interface ReportRow {
  id?: string | number;
  nome?: string;
  curso?: string;
  ano_formacao?: string;
  situacao_profissional?: string;
  cargo?: string;
  empresa?: string;
  area?: string;
  relacao_formacao?: string;
  atuacao_atual_formacao?: string;
  momento_insercao?: string;
  atualizado_em?: string;
}

export interface InstitutionalReport {
  generated_at?: string;
  filters?: ReportFilters;
  total_base?: number;
  employment?: EmploymentCounts;
  by_course?: CourseReport[];
  employment_rate?: number | null;
  known_status_count?: number;
  coverage_rate?: number;
  available_courses?: string[];
  available_years?: string[];
  courses?: string[];
  years?: string[];
  warning?: string;
  storage_status?: string;
  success?: boolean;
  total_egressos?: number;
  total_alunos?: number;
  atuacao_profissional_identificada?: number;
  continuidade_academica_identificada?: number;
  percentual_atuacao_profissional?: number;
  relacao_direta?: number;
  percentual_relacao_direta?: number;
  relacao_parcial?: number;
  percentual_relacao_parcial?: number;
  trajetorias_relacionadas?: number;
  percentual_trajetorias_relacionadas?: number;
  areas?: Array<{ area: string; count: number }>;
  empresas?: Array<{ empresa: string; count: number }>;
  cursos?: Array<{ curso: string; count: number }>;
  anos?: Array<{ ano: string; count: number }>;
  relacao_formacao?: Array<{ categoria: string; count: number }>;
  momentos_insercao?: Array<{ momento: string; count: number }>;
  situacoes_profissionais?: Array<{ situacao: string; count: number }>;
  tipos_organizacao?: Array<{ tipo: string; count: number }>;
  atuacao_atual_formacao?: Array<{ situacao: string; count: number }>;
  tabela?: ReportRow[];
  resumo_executivo?: string;
}

export interface StudentFilters {
  page?: number;
  page_size?: number;
  q?: string;
  course?: string;
  year?: string;
  employment?: string;
  relation?: string;
}

export interface StudentPage {
  success: boolean;
  students: StudentRecord[];
  total: number;
  total_base: number;
  page: number;
  page_size: number;
  total_pages: number;
  courses: string[];
  years: string[];
  warning?: string;
  storage_status?: string;
}

export interface ReportFilters {
  course?: string;
  year?: string;
}

export interface EmploymentCounts {
  employed: number;
  unemployed: number;
  unknown: number;
}

export interface CourseReport extends EmploymentCounts {
  coverage_rate?: number;
  course: string;
  total: number;
  continuidade_academica_identificada: number;
  atuacao_relacionada_formacao: number;
  known_status_count: number;
  employment_rate: number | null;
}
