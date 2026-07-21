import re
from typing import Any, Dict, List


TECH_KEYWORDS = [
    "python", "java", "javascript", "typescript", "php", "c#", "c++",
    "react", "vue", "angular", "flutter", "dart", "node", "fastapi",
    "flask", "django", "laravel", "spring", "mysql", "postgresql",
    "mongodb", "supabase", "firebase", "docker", "git", "github",
    "api", "rest", "graphql", "power bi", "excel", "sql", "linux",
    "html", "css", "tailwind", "bootstrap", "figma"
]


def _flatten_text(value: Any) -> List[str]:
    texts = []

    if value is None:
        return texts

    if isinstance(value, str):
        clean = re.sub(r"\s+", " ", value).strip()
        if clean:
            texts.append(clean)
        return texts

    if isinstance(value, dict):
        for v in value.values():
            texts.extend(_flatten_text(v))
        return texts

    if isinstance(value, list):
        for item in value:
            texts.extend(_flatten_text(item))
        return texts

    if isinstance(value, (int, float)):
        texts.append(str(value))

    return texts


def _find_first(data: Dict[str, Any], possible_keys: List[str]):
    for key in possible_keys:
        if key in data and data[key]:
            return data[key]
    return None


def _extract_from_linkedin(linkedin: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(linkedin, dict):
        return {}

    experiences = (
        linkedin.get("experiences")
        or linkedin.get("experience")
        or linkedin.get("positions")
        or linkedin.get("position")
        or []
    )

    education = (
        linkedin.get("education")
        or linkedin.get("educations")
        or linkedin.get("schools")
        or []
    )

    certifications = (
        linkedin.get("certifications")
        or linkedin.get("licenses_and_certifications")
        or linkedin.get("licenses")
        or []
    )

    current_position = None
    current_company = None

    if isinstance(experiences, list) and experiences:
        first_exp = experiences[0]
        if isinstance(first_exp, dict):
            current_position = _find_first(first_exp, ["title", "position", "cargo", "role"])
            current_company = _find_first(first_exp, ["company", "company_name", "empresa", "organization"])

    name = _find_first(linkedin, ["name", "full_name", "nome"])
    headline = _find_first(linkedin, ["headline", "subtitle", "about", "summary"])
    location = _find_first(linkedin, ["location", "localizacao", "localização"])

    return {
        "nome": name,
        "titulo_profissional": headline,
        "localizacao": location,
        "cargo_atual": current_position,
        "empresa_atual": current_company,
        "experiencias": experiences,
        "formacao": education,
        "certificacoes": certifications,
        "texto_linkedin": _flatten_text(linkedin),
    }


def _extract_from_github(github: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(github, dict):
        return {}

    repos = github.get("projetos_recentes") or github.get("repos") or github.get("repositories") or []

    languages = []
    projects = []

    if isinstance(repos, list):
        for repo in repos:
            if not isinstance(repo, dict):
                continue

            lang = repo.get("linguagem") or repo.get("language")
            if lang:
                languages.append(str(lang))

            projects.append({
                "nome": repo.get("nome") or repo.get("name"),
                "descricao": repo.get("descrição") or repo.get("description"),
                "linguagem": lang,
                "topicos": repo.get("tópicos") or repo.get("topics") or [],
                "url": repo.get("url") or repo.get("html_url"),
            })

    return {
        "github_username": github.get("username"),
        "github_bio": github.get("bio"),
        "github_empresa": github.get("empresa") or github.get("company"),
        "github_localizacao": github.get("localização") or github.get("location"),
        "repositorios_publicos": github.get("repositórios_publicos") or github.get("public_repos"),
        "linguagens_github": list(dict.fromkeys(languages)),
        "projetos": projects,
        "texto_github": _flatten_text(github),
    }


def detectar_tecnologias(textos: List[str]) -> List[str]:
    joined = " ".join(textos).lower()
    detected = []

    for tech in TECH_KEYWORDS:
        if tech.lower() in joined:
            detected.append(tech)

    return sorted(set(detected), key=str.lower)


def _tem_dado_util(payload: Dict[str, Any]) -> bool:
    if not isinstance(payload, dict):
        return False

    texto = " ".join(_flatten_text(payload)).strip().lower()

    if not texto:
        return False

    valores_ruins = {
        "none",
        "null",
        "não encontrado",
        "nao encontrado",
        "erro",
        "{}",
        "[]",
    }

    return texto not in valores_ruins and len(texto) > 20


def montar_contexto_estruturado(dados_consolidados: Dict[str, Any]) -> Dict[str, Any]:
    linkedin_raw = dados_consolidados.get("LinkedIn") or {}
    github_raw = dados_consolidados.get("GitHub") or {}

    linkedin = _extract_from_linkedin(linkedin_raw)
    github = _extract_from_github(github_raw)

    all_texts = []
    all_texts.extend(linkedin.get("texto_linkedin", []))
    all_texts.extend(github.get("texto_github", []))

    tecnologias = detectar_tecnologias(all_texts)

    fontes_com_dados = []

    if _tem_dado_util(linkedin_raw) and not linkedin_raw.get("erro"):
        fontes_com_dados.append("LinkedIn")

    if _tem_dado_util(github_raw) and not github_raw.get("erro"):
        fontes_com_dados.append("GitHub")

    experiencias_normalizadas = []
    experiencias = linkedin.get("experiencias") or []

    if isinstance(experiencias, list):
        for exp in experiencias:
            if not isinstance(exp, dict):
                continue

            cargo = (
                exp.get("title")
                or exp.get("position")
                or exp.get("cargo")
                or exp.get("role")
            )

            empresa = (
                exp.get("company")
                or exp.get("company_name")
                or exp.get("empresa")
                or exp.get("organization")
            )

            periodo = (
                exp.get("date_range")
                or exp.get("periodo")
                or exp.get("duration")
                or exp.get("starts_at")
                or exp.get("start_date")
            )

            descricao = (
                exp.get("description")
                or exp.get("descricao")
                or exp.get("summary")
            )

            if cargo or empresa or descricao:
                experiencias_normalizadas.append({
                    "cargo": str(cargo) if cargo else None,
                    "empresa": str(empresa) if empresa else None,
                    "periodo": str(periodo) if periodo else None,
                    "descricao": str(descricao) if descricao else None,
                })

    formacoes_normalizadas = []
    formacoes = linkedin.get("formacao") or []

    if isinstance(formacoes, list):
        for edu in formacoes:
            if not isinstance(edu, dict):
                continue

            instituicao = (
                edu.get("school")
                or edu.get("school_name")
                or edu.get("instituicao")
                or edu.get("institution")
            )

            curso = (
                edu.get("degree")
                or edu.get("field_of_study")
                or edu.get("curso")
                or edu.get("degree_name")
            )

            periodo = (
                edu.get("date_range")
                or edu.get("periodo")
                or edu.get("starts_at")
                or edu.get("start_date")
            )

            descricao = (
                edu.get("description")
                or edu.get("descricao")
            )

            if instituicao or curso or descricao:
                formacoes_normalizadas.append({
                    "instituicao": str(instituicao) if instituicao else None,
                    "curso": str(curso) if curso else None,
                    "periodo": str(periodo) if periodo else None,
                    "descricao": str(descricao) if descricao else None,
                })

    projetos_normalizados = []

    for projeto in github.get("projetos") or []:
        if not isinstance(projeto, dict):
            continue

        tecnologias_projeto = []

        if projeto.get("linguagem"):
            tecnologias_projeto.append(str(projeto.get("linguagem")))

        topicos = projeto.get("topicos") or []
        if isinstance(topicos, list):
            tecnologias_projeto.extend([str(t) for t in topicos if t])

        projetos_normalizados.append({
            "nome": projeto.get("nome"),
            "descricao": projeto.get("descricao"),
            "tecnologias": sorted(set(tecnologias_projeto)),
            "fonte": "GitHub",
            "url": projeto.get("url"),
        })

    competencias_detectadas = []

    texto_total = " ".join(all_texts).lower()

    mapa_competencias = {
        "Desenvolvimento de software": ["software", "sistema", "desenvolvimento", "programação", "api"],
        "Backend": ["backend", "api", "fastapi", "flask", "django", "spring", "node"],
        "Frontend": ["frontend", "react", "vue", "angular", "html", "css", "javascript"],
        "Banco de dados": ["sql", "mysql", "postgresql", "mongodb", "banco de dados"],
        "Dados e análise": ["dados", "power bi", "excel", "analytics", "dashboard"],
        "Pesquisa": ["pesquisa", "iniciação científica", "científica", "científico"],
        "Gestão/Liderança": ["coordenador", "gerente", "diretor", "lead", "líder", "gestor"],
    }

    for competencia, termos in mapa_competencias.items():
        if any(termo in texto_total for termo in termos):
            competencias_detectadas.append(competencia)

    evidencias = []

    if linkedin.get("cargo_atual"):
        evidencias.append({
            "fonte": "LinkedIn",
            "campo": "cargo_atual",
            "descricao": str(linkedin["cargo_atual"]),
        })

    if linkedin.get("empresa_atual"):
        evidencias.append({
            "fonte": "LinkedIn",
            "campo": "empresa_atual",
            "descricao": str(linkedin["empresa_atual"]),
        })

    for exp in experiencias_normalizadas[:8]:
        evidencias.append({
            "fonte": "LinkedIn",
            "campo": "experiencia",
            "descricao": f"{exp.get('cargo') or 'Cargo não informado'} em {exp.get('empresa') or 'empresa não informada'}",
        })

    for projeto in projetos_normalizados[:8]:
        evidencias.append({
            "fonte": "GitHub",
            "campo": "projeto",
            "descricao": f"{projeto.get('nome') or 'Projeto sem nome'}: {projeto.get('descricao') or 'sem descrição'}",
        })

    for tech in tecnologias[:20]:
        evidencias.append({
            "fonte": "Dados públicos",
            "campo": "tecnologia",
            "descricao": tech,
        })

    formacao_resumo = None
    if formacoes_normalizadas:
        primeira = formacoes_normalizadas[0]
        formacao_resumo = " - ".join(
            str(x)
            for x in [
                primeira.get("curso"),
                primeira.get("instituicao"),
                primeira.get("periodo"),
            ]
            if x
        )

    return {
        "fontes_com_dados": fontes_com_dados,

        "perfil_sintetico": {
            "nome": linkedin.get("nome") or github.get("github_username"),
            "titulo_profissional": linkedin.get("titulo_profissional") or github.get("github_bio"),
            "localizacao": linkedin.get("localizacao") or github.get("github_localizacao"),
            "cargo_atual": linkedin.get("cargo_atual"),
            "empresa_atual": linkedin.get("empresa_atual") or github.get("github_empresa"),
            "formacao_resumo": formacao_resumo,
        },

        "linkedin": linkedin,
        "github": github,

        "experiencias_normalizadas": experiencias_normalizadas,
        "formacoes_normalizadas": formacoes_normalizadas,
        "certificacoes_normalizadas": linkedin.get("certificacoes") or [],
        "projetos_normalizados": projetos_normalizados,

        "tecnologias_detectadas": tecnologias,
        "competencias_detectadas": competencias_detectadas,
        "evidencias_pre_processadas": evidencias[:40],

        "texto_consolidado": all_texts[:160],

        "erros_fontes": {
            "LinkedIn": linkedin_raw.get("erro") if isinstance(linkedin_raw, dict) else None,
            "GitHub": github_raw.get("erro") if isinstance(github_raw, dict) else None,
        },
    }