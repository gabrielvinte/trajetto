import json
import os
import re
import sys
import threading
from typing import Any, Dict, Optional
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from openai import OpenAI
from supabase import Client, create_client


def ensure_utf8_output() -> None:
    """Evita caracteres quebrados no terminal do Windows."""
    for stream in (sys.stdout, sys.stderr):
        if getattr(stream, "encoding", None) and stream.encoding.lower() != "utf-8":
            stream.reconfigure(encoding="utf-8", errors="replace")


ensure_utf8_output()
load_dotenv(override=True)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("FLASK_SECRET_KEY", "farejador-secret-key")

supabase: Optional[Client] = None
status_lock = threading.Lock()

INITIAL_TASK_STATUS: Dict[str, Any] = {
    "running": False,
    "progress": "Aguardando análise...",
    "extracted_content": None,
    "error": None,
    "student_data": {},
}

task_status: Dict[str, Any] = INITIAL_TASK_STATUS.copy()

YEAR_PATTERN = re.compile(r"\b(?:19[9][0-9]|20[0-3][0-9])\b")
VALORES_NULOS = {"", "não encontrado", "nao encontrado", "null", "none", "n/a", "não informado", "nao informado"}


ANALISE_SCHEMA = {
    "name": "analise_egresso",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "nome": {
                "type": ["string", "null"],
                "description": "Nome do egresso/aluno analisado, se disponível.",
            },
            "cargo": {
                "type": ["string", "null"],
                "description": "Cargo atual ou principal. Combine cargos simultâneos com barra.",
            },
            "empresa": {
                "type": ["string", "null"],
                "description": "Empresa atual ou principal. Combine empresas simultâneas com barra.",
            },
            "localização": {
                "type": ["string", "null"],
                "description": "Cidade, estado ou país identificados nos dados.",
            },
            "área": {
                "type": ["string", "null"],
                "description": "Área de atuação profissional, como Desenvolvimento, Dados, Suporte, Pesquisa, Gestão ou Educação.",
            },
            "formação": {
                "type": ["string", "null"],
                "description": "Formação acadêmica com datas, quando disponíveis.",
            },
            "histórico": {
                "type": ["string", "null"],
                "description": "Resumo da trajetória profissional encontrada nos dados.",
            },
            "certificações": {
                "type": ["string", "null"],
                "description": "Certificações, cursos ou qualificações complementares encontradas.",
            },
            "impacto": {
                "type": ["string", "null"],
                "description": "Avaliação do impacto da graduação com base apenas nas evidências disponíveis.",
            },
            "redes_analisadas": {
                "type": ["string", "null"],
                "description": "Redes com dados úteis, por exemplo: LinkedIn, GitHub ou LinkedIn / GitHub.",
            },
            "resumo": {
                "type": ["string", "null"],
                "description": "Resumo executivo técnico, denso e fiel aos dados coletados.",
            },
            "conclusoes": {
                "type": ["string", "null"],
                "description": "Conclusões objetivas sobre inserção profissional e relação com a formação.",
            },
            "primeiro_emprego": {
                "type": ["string", "null"],
                "description": "Primeiro emprego, estágio ou experiência identificada.",
            },
            "ano_primeiro_emprego": {
                "type": ["string", "null"],
                "description": "Ano do primeiro emprego/estágio, se identificado com evidência.",
            },
            "tecnologias": {
                "type": ["string", "null"],
                "description": "Tecnologias, linguagens, frameworks, bancos de dados e ferramentas identificadas.",
            },
            "regime_trabalho": {
                "type": ["string", "null"],
                "description": "Regime de trabalho, como presencial, remoto, híbrido, CLT, estágio ou autônomo, se houver evidência.",
            },
            "insights": {
                "type": ["string", "null"],
                "description": "Principais insights da trajetória."
            }
        },
        "required": [
            "nome",
            "cargo",
            "empresa",
            "localização",
            "área",
            "formação",
            "histórico",
            "certificações",
            "impacto",
            "redes_analisadas",
            "resumo",
            "conclusões",
            "primeiro_emprego",
            "ano_primeiro_emprego",
            "tecnologias",
            "regime_trabalho",
            "insights"
        ],
    },
}


# ==========================================
# FUNÇÕES DE APOIO
# ==========================================


def update_task_status(**updates: Any) -> None:
    with status_lock:
        task_status.update(updates)


def get_task_status_snapshot() -> Dict[str, Any]:
    with status_lock:
        return dict(task_status)


def reset_task_status() -> None:
    global task_status
    with status_lock:
        task_status = INITIAL_TASK_STATUS.copy()
        task_status["progress"] = ""


def require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Variável de ambiente ausente: {name}")
    return value


def get_supabase_client() -> Client:
    global supabase
    if supabase is None:
        supabase_url = require_env("SUPABASE_URL")
        supabase_key = require_env("SUPABASE_KEY")
        supabase = create_client(supabase_url, supabase_key)
    return supabase


def get_openai_client() -> OpenAI:
    return OpenAI(api_key=require_env("OPENAI_API_KEY"))


def normalizar_valor(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        value = re.sub(r"\s+", " ", value).strip()
        if value.lower() in VALORES_NULOS:
            return None
        return value
    return value


def limpar_campos_vazios(dados: Dict[str, Any]) -> Dict[str, Any]:
    limpo: Dict[str, Any] = {}
    for key, value in dados.items():
        valor_normalizado = normalizar_valor(value)
        if valor_normalizado is not None:
            limpo[key] = valor_normalizado
    return limpo


def extrair_username(url: str, plataforma: str = "") -> str:
    """
    Extrai username de URLs do LinkedIn/GitHub ou retorna o texto limpo
    quando o usuário informa apenas o username.
    """
    if not url:
        return ""

    url_limpa = url.strip().rstrip("/")
    if not url_limpa:
        return ""

    if "://" not in url_limpa:
        return url_limpa.split("?")[0].strip("/")

    parsed = urlparse(url_limpa)
    partes = [p for p in parsed.path.split("/") if p]

    if not partes:
        return ""

    dominio = parsed.netloc.lower()

    if "linkedin.com" in dominio:
        # Ex.: linkedin.com/in/usuario
        if partes[0].lower() in {"in", "pub"} and len(partes) >= 2:
            return partes[1]
        return partes[-1]

    if "github.com" in dominio:
        # Ex.: github.com/usuario
        return partes[0]

    return partes[-1]


# ==========================================
# FUNÇÕES DE INTEGRAÇÃO DE APIs
# ==========================================


def get_linkedin_data(url: str) -> dict:
    if not url:
        return {}

    username = extrair_username(url, "linkedin")
    if not username:
        return {"erro": "URL/username do LinkedIn inválido"}

    api_key = os.environ.get("LINKDAPI_KEY")
    if not api_key:
        return {"erro": "Chave LINKDAPI_KEY ausente"}

    endpoint = f"https://linkdapi.com/api/v1/profile/full?username={username}"
    headers = {"X-linkdapi-apikey": api_key}

    try:
        response = requests.get(endpoint, headers=headers, timeout=20)
        if response.status_code == 200:
            return response.json()
        return {
            "erro": f"LinkdAPI retornou status {response.status_code}",
            "username": username,
        }
    except requests.RequestException as exc:
        return {"erro": f"Falha ao consultar LinkdAPI: {exc}", "username": username}
    except ValueError as exc:
        return {"erro": f"Resposta inválida da LinkdAPI: {exc}", "username": username}


def get_github_data(url: str) -> dict:
    if not url:
        return {}

    username = extrair_username(url, "github")
    if not username:
        return {"erro": "URL/username do GitHub inválido"}

    headers = {"Accept": "application/vnd.github.v3+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        user_response = requests.get(
            f"https://api.github.com/users/{username}",
            headers=headers,
            timeout=20,
        )
        repos_response = requests.get(
            f"https://api.github.com/users/{username}/repos?sort=updated&per_page=5&type=owner",
            headers=headers,
            timeout=20,
        )

        if user_response.status_code != 200:
            return {
                "erro": f"GitHub retornou status {user_response.status_code} ao buscar usuário",
                "username": username,
            }

        user_data = user_response.json()
        repos_data = repos_response.json() if repos_response.status_code == 200 else []

        projetos = []
        if isinstance(repos_data, list):
            for repo in repos_data:
                projetos.append(
                    {
                        "nome": repo.get("name"),
                        "descrição": repo.get("description"),
                        "linguagem": repo.get("language"),
                        "tópicos": repo.get("topics", []),
                        "url": repo.get("html_url"),
                        "atualizado_em": repo.get("updated_at"),
                    }
                )

        return {
            "username": username,
            "nome": user_data.get("name"),
            "bio": user_data.get("bio"),
            "empresa": user_data.get("company"),
            "localização": user_data.get("location"),
            "blog": user_data.get("blog"),
            "perfil": user_data.get("html_url"),
            "repositórios_publicos": user_data.get("public_repos"),
            "projetos_recentes": projetos,
        }
    except requests.RequestException as exc:
        return {"erro": f"Falha ao consultar GitHub: {exc}", "username": username}
    except ValueError as exc:
        return {"erro": f"Resposta inválida do GitHub: {exc}", "username": username}


# ==========================================
# PROCESSAMENTO DE DADOS
# ==========================================


def enriquecer_dados_perfil(dados: Dict[str, Any], ano_graduacao_str: str = "") -> Dict[str, Any]:
    if not dados:
        return dados

    dados = limpar_campos_vazios(dados)
    texto = " ".join(str(v) for v in dados.values()).lower()
    tempo_insercao_anos = None
    tempo_insercao_meses = None
    primeiro_emprego_ano = None

    try:
        anos_grad = YEAR_PATTERN.findall(str(ano_graduacao_str))
        ano_formacao = int(anos_grad[-1]) if anos_grad else None

        campos_primeiro_emprego = " ".join(
            str(dados.get(campo, ""))
            for campo in ("ano_primeiro_emprego", "primeiro_emprego", "histórico")
        )
        anos_primeiro = YEAR_PATTERN.findall(campos_primeiro_emprego)

        if anos_primeiro:
            primeiro_emprego_ano = int(anos_primeiro[-1])

        if ano_formacao is not None and primeiro_emprego_ano is not None:
            tempo_insercao_anos = primeiro_emprego_ano - ano_formacao
            tempo_insercao_meses = tempo_insercao_anos * 12
    except Exception:
        # Enriquecimento não deve quebrar a análise principal.
        pass

    dados["primeiro_emprego_ano"] = primeiro_emprego_ano
    dados["tempo_insercao_anos"] = tempo_insercao_anos
    dados["tempo_insercao_meses"] = tempo_insercao_meses

    trilha = []
    if "estagi" in texto:
        trilha.append("Estagiário")
    if "suporte" in texto:
        trilha.append("Suporte")
    if any(t in texto for t in ("junior", "júnior", "jr")):
        trilha.append("Dev Júnior")
    if "pleno" in texto:
        trilha.append("Dev Pleno")
    if any(t in texto for t in ("senior", "sênior", "lead", "lider", "líder", "coordenador", "gerente")):
        trilha.append("Sênior/Liderança")
    if any(t in texto for t in ("pesquisador", "pesquisa", "iniciação científica", "científico")):
        trilha.append("Pesquisa")
    if any(t in texto for t in ("professor", "docente", "instrutor")):
        trilha.append("Educação")

    dados["trilha_carreira"] = list(dict.fromkeys(trilha))
    return dados

def calcular_scores(dados: Dict[str, Any]) -> Dict[str, Any]:
    score_empregabilidade = 0
    score_aderencia = 0

    texto = " ".join(str(v) for v in dados.values()).lower()

    indicadores = []

    if dados.get("cargo"):
        score_empregabilidade += 25
        indicadores.append("Empregado")

    if dados.get("empresa"):
        score_empregabilidade += 15

    if dados.get("tecnologias"):
        score_empregabilidade += 15
        score_aderencia += 20
        indicadores.append("Tecnologias identificadas")

    if any(t in texto for t in ["backend", "software", "dados", "api"]):
        score_aderencia += 25
        indicadores.append("Atua na área")

    if any(t in texto for t in ["pesquisa", "científica", "cientifico"]):
        score_aderencia += 15
        indicadores.append("Pesquisa")

    if any(t in texto for t in ["diretor", "coordenador", "líder", "lider"]):
        score_empregabilidade += 10
        indicadores.append("Liderança")

    if dados.get("tempo_insercao_meses") is not None:
        score_empregabilidade += 10

    score_empregabilidade = min(score_empregabilidade, 100)
    score_aderencia = min(score_aderencia, 100)

    impacto = "Baixo"

    media = (score_empregabilidade + score_aderencia) / 2

    if media >= 80:
        impacto = "Alto"
    elif media >= 60:
        impacto = "Médio"
    else:
        impacto = "Baixo"

    dados["score_empregabilidade"] = score_empregabilidade
    dados["score_aderencia"] = score_aderencia
    dados["nivel_impacto"] = impacto
    dados["indicadores"] = indicadores
    dados["quantidade_indicadores"] = len(indicadores)
    dados["media_score"] = round(
    (score_empregabilidade + score_aderencia) / 2,
    1
)

    return dados

def montar_prompt_analise(student_info: Dict[str, Any], dados_str: str) -> str:
    return f"""
Você é um especialista em análise de egressos avaliando evidências de alinhamento entre formação acadêmica e trajetória profissional.

ALUNO: {student_info.get('name')}
E-MAIL: {student_info.get('email')}
CURSO: {student_info.get('course')}
ANO DE FORMAÇÃO: {student_info.get('graduation_year')}

DADOS EXTRAÍDOS DAS APIs EM JSON:
{dados_str}

DIRETRIZES DE EXTRAÇÃO:
1. Analise apenas os dados fornecidos. Não invente informações.
2. Se não houver evidência suficiente para algum campo, retorne null.
3. Se houver mais de uma experiência atual, combine cargos e empresas usando barras.
   Exemplo: "Pesquisador / Diretor Científico" e "CEST / L.U.M.I.N.A.".
4. Em formação acadêmica, inclua datas exatas se estiverem disponíveis.
5. No resumo e no impacto, cite tecnologias, linguagens, frameworks, bancos de dados e projetos encontrados.
6. Se os dados indicarem período/semestre do aluno, inclua isso no resumo.
7. Identifique as redes que tiveram dados úteis: LinkedIn, GitHub ou ambas.
8. O impacto deve conectar as evidências profissionais com a formação acadêmica, sem afirmar causalidade sem dados.
""".strip()


def analisar_com_openai(student_info: Dict[str, Any], dados_consolidados: Dict[str, Any]) -> Dict[str, Any]:
    dados_str = json.dumps(dados_consolidados, ensure_ascii=False, indent=2)[:12000]
    prompt = montar_prompt_analise(student_info, dados_str)

    client = get_openai_client()
    modelo = os.environ.get("OPENAI_MODEL", "gpt-5.5")

    response = client.chat.completions.create(
        model=modelo,
        messages=[
            {
                "role": "system",
                "content": (
                    "Você é um especialista em análise de egressos avaliando evidências de alinhamento entre a formação acadêmica e a trajetória profissional. "
                    "Analise apenas os dados fornecidos. Não invente informações. "
                    "Quando não houver evidência suficiente, retorne null. "
                    "Responda sempre em português do Brasil."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": ANALISE_SCHEMA,
        },
    )

    message = response.choices[0].message

    if getattr(message, "refusal", None):
        raise ValueError(f"A OpenAI recusou a solicitação: {message.refusal}")

    result_text = message.content
    if not result_text:
        raise ValueError("A OpenAI não retornou conteúdo na resposta.")

    try:
        parsed_json = json.loads(result_text)
    except json.JSONDecodeError as exc:
        trecho = result_text[:500]
        raise ValueError(f"A OpenAI retornou um JSON inválido: {exc}. Trecho recebido: {trecho}") from exc

    return limpar_campos_vazios(parsed_json)


def run_analysis_task(student_info: Dict[str, Any]):
    def run_in_background() -> None:
        try:
            update_task_status(
                running=True,
                error=None,
                extracted_content=None,
                student_data=student_info or {},
                progress="Puxando dados instantâneos (LinkdAPI e GitHub)...",
            )
            print("\n🔄 Extraindo dados via API...")

            urls = student_info.get("network_urls", {}) or {}
            dados_consolidados = {
                "LinkedIn": get_linkedin_data(urls.get("LinkedIn", "")),
                "GitHub": get_github_data(urls.get("GitHub", "")),
            }

            update_task_status(progress="Analisando impacto com GPT...")
            print("🧠 Processando com OpenAI GPT...")

            parsed_json = analisar_com_openai(student_info, dados_consolidados)

            update_task_status(progress="Finalizando...")
            extracted_content = enriquecer_dados_perfil(
                parsed_json,
                student_info.get("graduation_year", ""),
            )

            extracted_content = calcular_scores(extracted_content)
            
            update_task_status(
                extracted_content=extracted_content,
                running=False,
                progress="Análise concluída com sucesso!",
            )
            print("✅ Análise finalizada.")

        except Exception as exc:
            update_task_status(
                error=str(exc),
                progress="Erro durante análise",
                running=False,
            )
            print(f"❌ ERRO: {exc}")

    thread = threading.Thread(target=run_in_background, daemon=True)
    thread.start()
    return thread


# ==========================================
# ROTAS FLASK
# ==========================================


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/execute", methods=["POST"])
def execute_task():
    data = request.get_json(silent=True) or {}
    student_name = (data.get("student_name") or "").strip()

    if not student_name:
        return jsonify({"error": "Nome do aluno é obrigatório"}), 400

    if get_task_status_snapshot().get("running"):
        return jsonify({"error": "Já existe uma análise em execução"}), 409

    run_analysis_task(
        {
            "name": student_name,
            "email": data.get("student_email", ""),
            "graduation_year": data.get("graduation_year", ""),
            "course": data.get("course", ""),
            "social_networks": data.get("social_networks", []),
            "network_urls": data.get("network_urls", {}),
        }
    )
    return jsonify({"message": "Análise iniciada", "student": student_name}), 202


@app.route("/api/status", methods=["GET"])
def get_status():
    return jsonify(get_task_status_snapshot())


@app.route("/api/clear", methods=["POST"])
def clear_status():
    reset_task_status()
    return jsonify({"message": "Status limpo"})


@app.route("/api/save", methods=["POST"])
def save_student():
    try:
        data = request.get_json(silent=True) or {}
        student_name = (data.get("student_name") or "").strip()

        if not student_name:
            return jsonify({"success": False, "message": "Nome do aluno é obrigatório"}), 400

        conteudo = enriquecer_dados_perfil(
            data.get("extracted_content", {}) or {},
            data.get("graduation_year", ""),
        )

        conteudo = calcular_scores(conteudo)

        student_record = {
            "student_name": student_name,
            "student_email": data.get("student_email"),
            "graduation_year": data.get("graduation_year"),
            "course": data.get("course"),
            "extracted_content": conteudo,
            "networks": data.get("networks", data.get("social_networks", [])),
            "network_urls": data.get("network_urls", {}),
        }

        db = get_supabase_client()
        existing = db.table("alunos").select("id").ilike("student_name", student_name).execute()

        if existing.data:
            db.table("alunos").update(student_record).eq("id", existing.data[0]["id"]).execute()
        else:
            db.table("alunos").insert(student_record).execute()

        return jsonify({"success": True, "message": "Salvo com sucesso"}), 200
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc)}), 500


@app.route("/api/students", methods=["GET"])
def get_students():
    try:
        db = get_supabase_client()
        res = db.table("alunos").select("*").order("saved_at", desc=True).execute()
        return jsonify({"success": True, "students": res.data, "total": len(res.data)}), 200
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc)}), 500


@app.route("/api/students/<id>", methods=["GET", "DELETE"])
def gerenciar_aluno(id):
    try:
        db = get_supabase_client()

        if request.method == "GET":
            res = db.table("alunos").select("*").eq("id", id).execute()
            if not res.data:
                return jsonify({"success": False, "message": "Aluno não encontrado"}), 404
            return jsonify({"success": True, "student": res.data[0]}), 200

        db.table("alunos").delete().eq("id", id).execute()
        return jsonify({"success": True}), 200
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc)}), 500

@app.route("/api/relatorio", methods=["GET"])
def get_relatorio():
    try:
        db = get_supabase_client()
        students = db.table("alunos").select("extracted_content").execute().data or []

        areas_count: Dict[str, int] = {}
        empresas_count: Dict[str, int] = {}

        mercado = 0

        impacto_alto = 0
        impacto_medio = 0
        impacto_baixo = 0

        soma_empregabilidade = 0
        soma_aderencia = 0

        alunos_com_score = 0

        for student in students:
            content = student.get("extracted_content") or {}

            cargo = str(content.get("cargo", "")).strip().lower()
            empresa = str(content.get("empresa", "")).strip()
            area = str(content.get("área", "Não especificada")).strip() or "Não especificada"

            if cargo and cargo not in VALORES_NULOS:
                mercado += 1

            score_empregabilidade = content.get("score_empregabilidade")
            score_aderencia = content.get("score_aderencia")
            nivel_impacto = content.get("nivel_impacto")

            if isinstance(score_empregabilidade, (int, float)):
                soma_empregabilidade += score_empregabilidade

            if isinstance(score_aderencia, (int, float)):
                soma_aderencia += score_aderencia

            if (
                isinstance(score_empregabilidade, (int, float))
                and isinstance(score_aderencia, (int, float))
            ):
                alunos_com_score += 1

            if nivel_impacto == "Alto":
                impacto_alto += 1
            elif nivel_impacto == "Médio":
                impacto_medio += 1
            else:
                impacto_baixo += 1

            if area.lower() not in VALORES_NULOS:
                areas_count[area] = areas_count.get(area, 0) + 1

            if empresa and empresa.lower() not in VALORES_NULOS:
                empresas_count[empresa] = empresas_count.get(empresa, 0) + 1

        media_empregabilidade = (
            round(soma_empregabilidade / alunos_com_score, 1)
            if alunos_com_score > 0
            else 0
        )

        media_aderencia = (
            round(soma_aderencia / alunos_com_score, 1)
            if alunos_com_score > 0
            else 0
        )

        return jsonify(
            {
                "success": True,

                "total_alunos": len(students),

                "mercado_trabalho": mercado,

                "media_empregabilidade": media_empregabilidade,
                "media_aderencia": media_aderencia,

                "impacto_alto": impacto_alto,
                "impacto_medio": impacto_medio,
                "impacto_baixo": impacto_baixo,

                "areas": [
                    {
                        "area": area,
                        "count": count
                    }
                    for area, count in sorted(
                        areas_count.items(),
                        key=lambda item: item[1],
                        reverse=True
                    )
                ],

                "empresas": [
                    {
                        "empresa": empresa,
                        "count": count
                    }
                    for empresa, count in sorted(
                        empresas_count.items(),
                        key=lambda item: item[1],
                        reverse=True
                    )[:10]
                ]
            }
        ), 200

    except Exception as exc:
        return jsonify(
            {
                "success": False,
                "message": str(exc)
            }
        ), 500
    
if __name__ == "__main__":
    app.run(debug=True, use_reloader=False, port=int(os.environ.get("PORT", 5000)))
