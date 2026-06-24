import json
import os
import re
import sys
import threading
import time
from datetime import datetime
from typing import Any, Dict

import requests
from google import genai # A importação do NOVO SDK
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from supabase import Client, create_client

def ensure_utf8_output():
    for stream in (sys.stdout, sys.stderr):
        if stream.encoding != "utf-8":
            stream.reconfigure(encoding="utf-8", errors="replace")

ensure_utf8_output()
load_dotenv(override=True)

app = Flask(__name__)
app.config["SECRET_KEY"] = "farejador-secret-key"

supabase_url = os.environ.get("SUPABASE_URL")
supabase_key = os.environ.get("SUPABASE_KEY")
supabase: Client = create_client(supabase_url, supabase_key)

task_status: Dict[str, Any] = {
    "running": False,
    "progress": "Aguardando análise...",
    "extracted_content": None,
    "error": None,
    "student_data": {}
}

YEAR_PATTERN = re.compile(r"\b(?:19[9][0-9]|20[0-2][0-9])\b")

# ==========================================
# FUNÇÕES DE INTEGRAÇÃO DE APIs
# ==========================================

def extrair_username(url: str, plataforma: str) -> str:
    url_limpa = url.strip().rstrip('/')
    return url_limpa.split('/')[-1]

def get_linkedin_data(url: str) -> dict:
    if not url: return {}
    username = extrair_username(url, 'linkedin')
    api_key = os.environ.get("LINKDAPI_KEY")
    if not api_key:
        return {"erro": "Chave de API ausente"}
        
    endpoint = f"https://linkdapi.com/api/v1/profile/full?username={username}"
    headers = {"X-linkdapi-apikey": api_key}
    
    try:
        response = requests.get(endpoint, headers=headers, timeout=10)
        if response.status_code == 200:
            return response.json()
        return {"erro": f"Status {response.status_code}"}
    except Exception as e:
        return {"erro": str(e)}

def get_github_data(url: str) -> dict:
    if not url: return {}
    username = extrair_username(url, 'github')
    headers = {"Accept": "application/vnd.github.v3+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token: headers["Authorization"] = f"token {token}"
        
    try:
        user_res = requests.get(f"https://api.github.com/users/{username}", headers=headers).json()
        repos_res = requests.get(f"https://api.github.com/users/{username}/repos?sort=updated&per_page=5", headers=headers).json()
        
        projetos = []
        if isinstance(repos_res, list):
            for r in repos_res:
                projetos.append({"nome": r.get("name"), "linguagem": r.get("language")})
                
        return {
            "bio": user_res.get("bio"),
            "empresa": user_res.get("company"),
            "projetos_recentes": projetos
        }
    except Exception as e:
        return {"erro": str(e)}

# ==========================================
# PROCESSAMENTO DE DADOS
# ==========================================

def enriquecer_dados_perfil(dados: Dict[str, Any], ano_graduacao_str: str = "") -> Dict[str, Any]:
    if not dados: return dados
    texto = " ".join(str(v) for v in dados.values()).lower()
    tempo_insercao_anos, tempo_insercao_meses, primeiro_emprego_ano = None, None, None

    try:
        anos_grad = YEAR_PATTERN.findall(str(ano_graduacao_str))
        ano_formacao = int(anos_grad[-1]) if anos_grad else None
        ano_primeiro_extraido = dados.get("ano_primeiro_emprego")
        anos_primeiro = YEAR_PATTERN.findall(str(ano_primeiro_extraido))

        if anos_primeiro:
            primeiro_emprego_ano = int(anos_primeiro[-1])
        else:
            anos_historico = [int(a) for a in YEAR_PATTERN.findall(texto)]
            if anos_historico:
                primeiro_emprego_ano = min(anos_historico)

        if ano_formacao is not None and primeiro_emprego_ano is not None:
            tempo_insercao_anos = primeiro_emprego_ano - ano_formacao
            tempo_insercao_meses = tempo_insercao_anos * 12
    except Exception:
        pass

    dados["primeiro_emprego_ano"] = primeiro_emprego_ano
    dados["tempo_insercao_anos"] = tempo_insercao_anos
    dados["tempo_insercao_meses"] = tempo_insercao_meses

    trilha = []
    if "estagi" in texto: trilha.append("Estagiário")
    if "suporte" in texto: trilha.append("Suporte")
    if any(t in texto for t in ("junior", "júnior", "jr")): trilha.append("Dev Júnior")
    if "pleno" in texto: trilha.append("Dev Pleno")
    if any(t in texto for t in ("senior", "sênior", "lead")): trilha.append("Sênior/Liderança")

    dados["trilha_carreira"] = trilha
    return dados

def parse_resultado_analise(section_text):
    try:
        info = {
            "nome": None, "cargo": None, "empresa": None, "localização": None,
            "área": None, "formação": None, "histórico": None, "certificações": None,
            "impacto": None, "redes_analisadas": None, "resumo": None, "conclusões": None,
            "primeiro_emprego": None, "ano_primeiro_emprego": None, "tecnologias": None,
            "regime_trabalho": None
        }
        
        if section_text.startswith("RESULTADO_ANALISE:"):
            section_text = section_text[len("RESULTADO_ANALISE:"):].strip()
        
        chaves_validas = list(info.keys())
        pattern = r'(\w+):\s*([^:]*?)(?=(?:' + '|'.join(re.escape(k) + ':' for k in chaves_validas) + '|FIM_RESULTADO|$))'
        matches = re.finditer(pattern, section_text, re.IGNORECASE | re.DOTALL)
        
        for match in matches:
            key = match.group(1).strip().lower()
            value = match.group(2).strip()
            value = re.sub(r'\s+', ' ', value).strip()
            if key in info and value and value.lower() != "não encontrado":
                info[key] = value
        
        info = {k: v for k, v in info.items() if v and v.lower() != "não encontrado" and len(str(v)) > 2}
        return info if info else None
    except:
        return None

def extract_final_result(text):
    try:
        if "RESULTADO_ANALISE:" in text:
            start_idx = text.find("RESULTADO_ANALISE:")
            end_idx = text.find("FIM_RESULTADO", start_idx)
            if end_idx == -1: end_idx = len(text)
            return text[start_idx:end_idx].strip()
        return None
    except:
        return None

def run_analysis_task(student_info):
    global task_status
    
    def run_in_background():
        try:
            task_status['running'] = True
            task_status['error'] = None
            task_status['student_data'] = student_info or {}
            urls = student_info.get('network_urls', {})
            
            # 1. Coleta Rápida via APIs
            task_status['progress'] = 'Puxando dados instantâneos (LinkdAPI e GitHub)...'
            print("\n🔄 Extraindo dados via API...")
            
            dados_consolidados = {
                "LinkedIn": get_linkedin_data(urls.get("LinkedIn", "")),
                "GitHub": get_github_data(urls.get("GitHub", ""))
            }
            dados_str = json.dumps(dados_consolidados, ensure_ascii=False)[:8000]
            
            # 2. Análise com o Novo SDK do Gemini
            task_status['progress'] = 'Analisando impacto com Gemini...'
            print("🧠 Processando com Google GenAI...")
            
            prompt = f"""
            Você é um especialista em carreira avaliando o impacto da graduação na trajetória deste profissional de TI.
            
            ALUNO: {student_info.get('name')}
            ANO DE FORMAÇÃO: {student_info.get('graduation_year')}
            
            DADOS EXTRAÍDOS (JSON das APIs):
            {dados_str}
            
            DIRETRIZES DE EXTRAÇÃO (MUITO IMPORTANTE):
            1. Cargos e Empresas Simultâneas: Se o JSON mostrar que o profissional tem mais de uma experiência atual (presente), COMBINE os cargos e empresas usando barras. Exemplo: "Pesquisador / Diretor Científico" na empresa "CEST / L.U.M.I.N.A.".
            2. Formação Acadêmica: Sempre inclua as datas exatas (mês/ano de início e fim) se estiverem disponíveis nos dados.
            3. Precisão Técnica: No Resumo e no Impacto, cite explicitamente as linguagens, frameworks e bancos de dados (ex: Java, Spring Boot, PostgreSQL) e projetos específicos mencionados (ex: carteira digital).
            4. Período: Se a bio ou os dados indicarem em qual período/semestre o aluno está, inclua isso no Resumo.
            
            Retorne EXATAMENTE neste formato. Se não encontrar algo, escreva "não encontrado".
            
            RESULTADO_ANALISE:
            nome: [valor]
            cargo: [valor]
            empresa: [valor]
            localização: [valor]
            área: [valor]
            formação: [valor com datas]
            histórico: [valor]
            certificações: [valor]
            impacto: [Avaliação detalhando projetos e tecnologias]
            redes_analisadas: [Quais redes tinham dados úteis]
            resumo: [Resumo executivo denso e técnico]
            conclusões: [valor]
            primeiro_emprego: [valor]
            ano_primeiro_emprego: [valor]
            tecnologias: [Liste as tecnologias encontradas]
            regime_trabalho: [valor]
            FIM_RESULTADO
            """
            
            # Instancia o cliente puxando a API_KEY automaticamente do .env
            client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
            
            # Executa a geração de conteúdo
            response = client.models.generate_content(
                model='gemini-3.1-flash-lite', # Pegando o modelo mais atualizado da sua lista
                contents=prompt
            )
            
            result_text = response.text
            
            # 3. Formatação
            task_status['progress'] = 'Finalizando...'
            extracted_text = extract_final_result(result_text)
            
            if extracted_text:
                parsed_json = parse_resultado_analise(extracted_text)
                if parsed_json:
                    task_status['extracted_content'] = enriquecer_dados_perfil(parsed_json, student_info.get('graduation_year', ''))
                else:
                    task_status['error'] = 'Falha ao formatar o JSON'
            else:
                task_status['error'] = 'O modelo não retornou no formato correto'
                
            task_status['running'] = False
            task_status['progress'] = 'Análise concluída com sucesso!'
            print("✅ Análise finalizada.")
            
        except Exception as e:
            task_status['error'] = str(e)
            task_status['progress'] = 'Erro durante análise'
            task_status['running'] = False
            print(f"❌ ERRO: {str(e)}")
            
    thread = threading.Thread(target=run_in_background)
    thread.start()
    return thread

# ==========================================
# ROTAS FLASK
# ==========================================

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/execute', methods=['POST'])
def execute_task():
    data = request.json
    student_name = data.get('student_name', '')
    if not student_name: return jsonify({'error': 'Nome do aluno é obrigatório'}), 400
    if task_status['running']: return jsonify({'error': 'Em execução'}), 409
    
    run_analysis_task({
        'name': student_name,
        'email': data.get('student_email', ''),
        'graduation_year': data.get('graduation_year', ''),
        'course': data.get('course', ''),
        'social_networks': data.get('social_networks', []),
        'network_urls': data.get('network_urls', {})
    })
    return jsonify({'message': 'Iniciada', 'student': student_name})

@app.route('/api/status', methods=['GET'])
def get_status():
    return jsonify(task_status)

@app.route('/api/clear', methods=['POST'])
def clear_status():
    global task_status
    task_status = {"running": False, "progress": "", "extracted_content": None, "error": None, "student_data": {}}
    return jsonify({'message': 'Status limpo'})

@app.route('/api/save', methods=['POST'])
def save_student():
    try:
        data = request.get_json()
        student_record = {
            'student_name': data.get('student_name'),
            'student_email': data.get('student_email'),
            'graduation_year': data.get('graduation_year'),
            'course': data.get('course'),
            'extracted_content': enriquecer_dados_perfil(data.get('extracted_content', {}), data.get('graduation_year', '')),
            'networks': data.get('networks', data.get('social_networks', [])),
            'network_urls': data.get('network_urls', {})
        }
        
        existing = supabase.table('alunos').select('id').ilike('student_name', student_record['student_name']).execute()
        if len(existing.data) > 0:
            supabase.table('alunos').update(student_record).eq('id', existing.data[0]['id']).execute()
        else:
            supabase.table('alunos').insert(student_record).execute()
            
        return jsonify({'success': True, 'message': 'Salvo com sucesso'}), 200
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/students', methods=['GET'])
def get_students():
    try:
        res = supabase.table('alunos').select('*').order('saved_at', desc=True).execute()
        return jsonify({'success': True, 'students': res.data, 'total': len(res.data)}), 200
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/students/<id>', methods=['GET', 'DELETE'])
def gerenciar_aluno(id):
    try:
        if request.method == 'GET':
            res = supabase.table('alunos').select('*').eq('id', id).execute()
            return jsonify({'success': True, 'student': res.data[0]}) if res.data else jsonify({'success': False}), 404
        elif request.method == 'DELETE':
            supabase.table('alunos').delete().eq('id', id).execute()
            return jsonify({'success': True}), 200
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/relatorio', methods=['GET'])
def get_relatorio():
    try:
        students = supabase.table('alunos').select('extracted_content').execute().data
        mercado, impacto = 0, 0
        areas_count, empresas_count = {}, {}
        
        for s in students:
            content = s.get('extracted_content', {})
            cargo = content.get('cargo', '').lower()
            empresa = content.get('empresa', '')
            
            if cargo and cargo != 'não encontrado': mercado += 1
            if len(content.get('impacto', '')) > 10 and content.get('impacto', '').lower() != 'não encontrado': impacto += 1
            
            area = content.get('área', 'Não especificada')
            if area and area.lower() != 'não encontrado': areas_count[area] = areas_count.get(area, 0) + 1
            if empresa and empresa.lower() != 'não encontrado': empresas_count[empresa] = empresas_count.get(empresa, 0) + 1

        return jsonify({
            'success': True,
            'total_alunos': len(students),
            'mercado_trabalho': mercado,
            'com_impacto': impacto,
            'areas': [{'area': a, 'count': c} for a, c in sorted(areas_count.items(), key=lambda x: x[1], reverse=True)],
            'empresas': [{'empresa': e, 'count': c} for e, c in sorted(empresas_count.items(), key=lambda x: x[1], reverse=True)[:10]],
        }), 200
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)