from flask import Flask, render_template, request, jsonify
from browser_use import Agent, ChatGoogle
from dotenv import load_dotenv
from browser_use import Browser
import subprocess
import time
import requests
import asyncio
import threading
import os
import sys
import json
import re
from datetime import datetime
from pathlib import Path

# Força encoding UTF-8 no Windows para suportar emojis nos prints
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if sys.stderr.encoding != 'utf-8':
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

load_dotenv()

app = Flask(__name__)
app.config['SECRET_KEY'] = 'farejador-secret-key'

# Diretório para armazenar dados dos alunos
DADOS_DIR = Path('dados')
DADOS_DIR.mkdir(exist_ok=True)
STUDENTS_FILE = DADOS_DIR / 'alunos.json'

# Variável global para armazenar status da tarefa
task_status = {
    'running': False,
    'progress': 'Aguardando análise...',
    'extracted_content': None,  # Conteúdo JSON extraído e formatado
    'error': None,
    'student_data': {}
}

def garantir_chrome_debug():
    cdp_check_url = "http://127.0.0.1:9222/json/version"
    cdp_base_url = "http://127.0.0.1:9222"

    try:
        resp = requests.get(cdp_check_url, timeout=2)
        if resp.status_code == 200:
            return cdp_base_url
    except:
        pass

    chrome_paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
    ]

    chrome_path = next((p for p in chrome_paths if os.path.exists(p)), None)

    if not chrome_path:
        raise FileNotFoundError("Chrome não encontrado.")

    subprocess.Popen([
        chrome_path,
        "--remote-debugging-port=9222",
        "--user-data-dir=C:\\chrome-debug",
        "--no-first-run",
        "--no-default-browser-check",
    ])

    for _ in range(15):
        try:
            resp = requests.get(cdp_check_url, timeout=2)
            if resp.status_code == 200:
                return cdp_base_url
        except:
            pass
        time.sleep(1)

    raise TimeoutError("Chrome debug não respondeu na porta 9222.")

def enriquecer_dados_perfil(dados, ano_graduacao_str=""):
    if not dados:
        return dados

    texto = " ".join([
        str(dados.get("cargo", "")),
        str(dados.get("área", "")),
        str(dados.get("histórico", "")),
        str(dados.get("certificações", "")),
        str(dados.get("resumo", "")),
        str(dados.get("conclusões", ""))
    ]).lower()

    # -----------------------------
    # 1. Senioridade
    # -----------------------------
    cargo = str(dados.get("cargo", "")).lower()

    if any(x in cargo for x in ["estagiário", "estagio", "intern"]):
        nivel = "Estagiário"
    elif any(x in cargo for x in ["junior", "júnior", "jr"]):
        nivel = "Júnior"
    elif any(x in cargo for x in ["pleno", "mid", "analista"]):
        nivel = "Pleno"
    elif any(x in cargo for x in ["senior", "sênior", "sr", "lead", "tech lead", "coordenador"]):
        nivel = "Sênior/Liderança"
    else:
        nivel = "Não identificado"

    dados["nivel_carreira"] = nivel

    # -----------------------------
    # 2. Skills detectadas
    # -----------------------------
    skills_base = [
        "python", "java", "javascript", "typescript", "react", "next.js",
        "node.js", "nestjs", "express", "html", "css", "tailwind",
        "sql", "mysql", "postgresql", "mongodb", "firebase",
        "docker", "aws", "azure", "git", "github", "linux",
        "figma", "power bi", "excel", "api rest", "spring boot"
    ]

    skills_detectadas = []

    for skill in skills_base:
        if skill in texto:
            skills_detectadas.append(skill)

    dados["skills_detectadas"] = sorted(list(set(skills_detectadas)))

    # -----------------------------
    # 3. Gap Analysis com grade base
    # -----------------------------
    grade_cest_base = [
        "java", "html", "css", "javascript", "sql", "mysql",
        "git", "github", "python"
    ]

    skills_gap = [
        skill for skill in dados["skills_detectadas"]
        if skill not in grade_cest_base
    ]

    dados["skills_gap"] = skills_gap

    # -----------------------------
    # 4. Time-to-Hire
    # -----------------------------
    tempo_insercao_anos = None
    tempo_insercao_meses = None
    primeiro_emprego_ano = None

    try:
        anos_grad = re.findall(r'\b(19[9][0-9]|20[0-2][0-9])\b', str(ano_graduacao_str))
        ano_formacao = int(anos_grad[-1]) if anos_grad else None

        anos_historico = re.findall(r'\b(19[9][0-9]|20[0-2][0-9])\b', texto)
        anos_historico = [int(a) for a in anos_historico]

        if ano_formacao and anos_historico:
            primeiro_emprego_ano = min(anos_historico)
            tempo_insercao_anos = primeiro_emprego_ano - ano_formacao
            tempo_insercao_meses = tempo_insercao_anos * 12

    except Exception as e:
        print(f"Erro ao calcular Time-to-Hire: {e}")

    dados["primeiro_emprego_ano"] = primeiro_emprego_ano
    dados["tempo_insercao_anos"] = tempo_insercao_anos
    dados["tempo_insercao_meses"] = tempo_insercao_meses

    # -----------------------------
    # 5. Trilha de carreira simples
    # -----------------------------
    trilha = []

    if "estagi" in texto:
        trilha.append("Estagiário")
    if "suporte" in texto:
        trilha.append("Suporte")
    if "junior" in texto or "júnior" in texto or "jr" in texto:
        trilha.append("Dev Júnior")
    if "pleno" in texto:
        trilha.append("Dev Pleno")
    if "senior" in texto or "sênior" in texto or "lead" in texto:
        trilha.append("Sênior/Liderança")

    dados["trilha_carreira"] = trilha or [nivel]

    # -----------------------------
    # 6. Geografia simples
    # -----------------------------
    localizacao = str(dados.get("localização", "")).lower()

    if "são luís" in localizacao or "sao luis" in localizacao:
        dados["regiao_profissional"] = "São Luís/MA"
    elif "maranhão" in localizacao or "ma" in localizacao:
        dados["regiao_profissional"] = "Maranhão"
    elif any(cidade in localizacao for cidade in ["são paulo", "sao paulo", "florianópolis", "florianopolis", "rio de janeiro", "curitiba"]):
        dados["regiao_profissional"] = "Hub nacional"
    elif localizacao and localizacao != "não encontrado":
        dados["regiao_profissional"] = "Outra região"
    else:
        dados["regiao_profissional"] = "Não identificado"

    if "remoto" in texto or "home office" in texto or "remote" in texto:
        dados["regime_trabalho"] = "Home Office"
    elif "híbrido" in texto or "hybrid" in texto:
        dados["regime_trabalho"] = "Híbrido"
    elif "presencial" in texto:
        dados["regime_trabalho"] = "Presencial"
    else:
        dados["regime_trabalho"] = "Não identificado"

    return dados

def run_agent_task(task, student_info=None):
    """Executa o agente em uma thread separada com event loop própria"""
    global task_status
    
    def run_in_new_loop():
        try:
            timestamp_inicio = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            print(f"\n{'='*80}")
            print(f"🚀 INICIANDO ANÁLISE - {timestamp_inicio}")
            print(f"{'='*80}\n")
            
            task_status['running'] = True
            task_status['progress'] = 'Iniciando análise de perfil...'
            task_status['error'] = None
            task_status['student_data'] = student_info or {}
            
            # Constrói prompt SIMPLES e direto
            enhanced_task = f"""
Você é um assistente que analisa perfis profissionais em redes sociais.

Tarefa:
{task}

Instruções:
1. Acesse os perfis fornecidos (LinkedIn, GitHub, etc)
2. Extraia as seguintes informações se disponíveis:
   - Nome completo
   - Cargo/Posição atual
   - Empresa atual
   - Localização geográfica
   - Área de atuação
   - Formação acadêmica
   - Experiência profissional anterior
   - Certificações e qualificações
   - Impacto da formação na carreira
   - Resumo profissional
   - Conclusões sobre o perfil
   

3. Retorne EXATAMENTE neste formato com QUEBRAS DE LINHA entre cada campo (substituindo os valores):

RESULTADO_ANALISE:
nome: [valor ou não encontrado]
cargo: [valor ou não encontrado]
empresa: [valor ou não encontrado]
localização: [valor ou não encontrado]
área: [valor ou não encontrado]
formação: [valor ou não encontrado]
histórico: [valor ou não encontrado]
certificações: [valor ou não encontrado]
impacto: [valor ou não encontrado]
redes_analisadas: [LinkedIn,GitHub ou outras]
resumo: [valor ou não encontrado]
conclusões: [valor ou não encontrado]
primeiro_emprego: [valor ou não encontrado]
ano_primeiro_emprego: [valor ou não encontrado]
tecnologias: [valor ou não encontrado]
regime_trabalho: [Home Office, Presencial, Híbrido ou não encontrado]
FIM_RESULTADO

⚠️ IMPORTANTE:
- CADA CAMPO deve estar em uma LINHA SEPARADA
- Use quebras de linha (\n) entre campos
- NÃO concatene campos sem quebra de linha
- NÃO adicione explicações, apenas o resultado no formato acima
resumo: [valor ou não encontrado]
conclusões: [valor ou não encontrado]
FIM_RESULTADO

Não adicione explicações, apenas o resultado no formato acima.
"""
            
            llm = ChatGoogle(model="gemini-flash-latest")

            cdp_url = garantir_chrome_debug()
            browser = Browser(cdp_url=cdp_url)

            agent = Agent(
            task=enhanced_task,
            llm=llm,
            browser=browser
                        )
            
            task_status['progress'] = 'Agente em execução - Analisando redes sociais...'
            
            timestamp_gemini_inicio = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            print(f"📝 ENVIANDO PARA AGENT - {timestamp_gemini_inicio}")
            
            # Executa o agente usando asyncio com nova event loop
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                result = loop.run_until_complete(agent.run())
            finally:
                loop.close()
            
            timestamp_gemini_fim = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            print(f"✅ RESPOSTA RECEBIDA - {timestamp_gemini_fim}\n")
            
            # Processa resultado - pode ser AgentHistoryList ou dict
            print(f"📋 TIPO DO RESULTADO: {type(result)}")
            
            # Extrai todas as informações disponíveis
            all_text = []
            
            if hasattr(result, 'all_results'):
                print(f"✅ Detectado AgentHistoryList com {len(result.all_results)} resultados")
                
                for i, action_result in enumerate(result.all_results):
                    # Coleta long_term_memory e extracted_content
                    if hasattr(action_result, 'long_term_memory') and action_result.long_term_memory:
                        memory = str(action_result.long_term_memory).strip()
                        if memory:
                            all_text.append(memory)
                    
                    if hasattr(action_result, 'extracted_content') and action_result.extracted_content:
                        content = str(action_result.extracted_content).strip()
                        if content:
                            all_text.append(content)
            
            result_text = '\n'.join(all_text) if all_text else str(result)
            
            print(f"\n{'='*80}")
            print(f"📤 TEXTO CONSOLIDADO (primeiros 2000 chars):")
            print(f"{'='*80}")
            print(result_text[:2000])
            print(f"{'='*80}\n")
            
            task_status['progress'] = 'Extractando dados estruturados...'
            
            # PRIMEIRO: Tenta extrair a seção Final Result/RESULTADO_ANALISE
            print(f"🔍 Buscando seção RESULTADO_ANALISE...")
            resultado_section = extract_final_result(result_text)
            
            if resultado_section:
                print(f"   ✅ Seção encontrada! Parseando...")
                extracted_json = parse_resultado_analise(resultado_section)
                
                if extracted_json:
                    print(f"   ✅ Dados parseados com sucesso!")
                else:
                    print(f"   ⚠️ Falha no parse, tentando JSON...")
                    extracted_json = extract_json_from_text(result_text)
            else:
                print(f"   ℹ️ Seção não encontrada, tentando JSON direto...")
                extracted_json = extract_json_from_text(result_text)
            
            if extracted_json and isinstance(extracted_json, dict):
                # ENRIQUECENDO OS DADOS AQUI 👇
                dados_enriquecidos = enriquecer_dados_perfil(extracted_json)
                
                timestamp_sucesso = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                print(f"\n✅ Dados estruturados extraídos com sucesso! - {timestamp_sucesso}")
                
                # ... (seus prints continuam iguais) ...
                
                task_status['extracted_content'] = dados_enriquecidos
                task_status['error'] = None
                
            elif isinstance(extracted_json, str):
                print(f"   ⚠️ Retorno é string, fazendo parse RESULTADO_ANALISE...")
                parsed_result = parse_resultado_analise(extracted_json)
                if parsed_result and isinstance(parsed_result, dict):
                    print(f"   ✅ String parseada com sucesso!")
                    
                    # ENRIQUECENDO OS DADOS AQUI 👇
                    dados_enriquecidos = enriquecer_dados_perfil(parsed_result)
                    
                    task_status['extracted_content'] = dados_enriquecidos
                    task_status['error'] = None
                else:
                    print(f"   ❌ Falha ao parsear string")
                    task_status['extracted_content'] = None
                    task_status['error'] = 'Erro ao estruturar dados'
            else:
                # Se não conseguiu extrair, marca erro
                timestamp_erro = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                print(f"\n❌ Falha na extração de dados estruturados - {timestamp_erro}")
                task_status['error'] = 'Não foi possível extrair dados estruturados'
                task_status['extracted_content'] = None
            
            timestamp_fim = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            task_status['progress'] = f'Análise concluída! ({timestamp_fim})'
            task_status['running'] = False
            
            print(f"\n{'='*80}")
            print(f"✅ ANÁLISE FINALIZADA - {timestamp_fim}")
            print(f"{'='*80}\n")
            
        except Exception as e:
            timestamp_erro = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            error_msg = str(e)
            print(f"\n❌ ERRO NA ANÁLISE - {timestamp_erro}")
            print(f"Tipo de erro: {type(e).__name__}")
            print(f"Mensagem: {error_msg}\n")
            task_status['error'] = error_msg
            task_status['progress'] = f'Erro durante análise ({timestamp_erro})'
            task_status['running'] = False
    
    # Cria e inicia thread com nova event loop
    thread = threading.Thread(target=run_in_new_loop)
    thread.daemon = False
    thread.start()
    return thread

def extract_final_result(text):
    """Extrai especificamente a seção RESULTADO_ANALISE do Final Result"""
    try:
        # Procura por "📄 Final Result:" ou "Final Result:"
        patterns = ["📄 Final Result:", "Final Result:", "RESULTADO_ANALISE:"]
        
        for pattern in patterns:
            if pattern in text:
                print(f"   ✅ Encontrado padrão: {pattern}")
                start_idx = text.find(pattern)
                
                # Se encontrou "Final Result:", pega o que vem depois
                if "Final Result:" in pattern:
                    start_idx = text.find("RESULTADO_ANALISE:", start_idx)
                    if start_idx == -1:
                        continue
                
                # Procura pelo FIM_RESULTADO
                end_idx = text.find("FIM_RESULTADO", start_idx)
                if end_idx == -1:
                    end_idx = len(text)
                
                section = text[start_idx:end_idx].strip()
                return section
        
        return None
    except Exception as e:
        print(f"   ❌ Erro ao extrair Final Result: {e}")
        return None

def parse_resultado_analise(section_text):
    """Parse da seção RESULTADO_ANALISE em um dicionário - Robusto para campos concatenados"""
    try:
        import re
        
        info = {
        "nome": None,
        "cargo": None,
        "empresa": None,
        "localização": None,
        "área": None,
        "formação": None,
        "histórico": None,
        "certificações": None,
        "impacto": None,
        "redes_analisadas": None,
        "resumo": None,
        "conclusões": None,
        "primeiro_emprego": None,
        "ano_primeiro_emprego": None,
        "tecnologias": None,
        "regime_trabalho": None
    }
        
        # Remove "RESULTADO_ANALISE:" do início
        if section_text.startswith("RESULTADO_ANALISE:"):
            section_text = section_text[len("RESULTADO_ANALISE:"):].strip()
        
        # Lista de chaves válidas em ordem de prioridade (para encontrar campos)
        chaves_validas = list(info.keys())
        
        # Padrão para encontrar campos e seus valores
        # Procura por "chave:" seguido de qualquer coisa até a próxima chave ou FIM
        pattern = r'(\w+):\s*([^:]*?)(?=(?:' + '|'.join(re.escape(k) + ':' for k in chaves_validas) + '|FIM_RESULTADO|$))'
        
        matches = re.finditer(pattern, section_text, re.IGNORECASE | re.DOTALL)
        
        for match in matches:
            key = match.group(1).strip().lower()
            value = match.group(2).strip()
            
            # Limpa quebras de linha extras dentro do valor
            value = re.sub(r'\s+', ' ', value).strip()
            
            if key in info and value and value.lower() != "não encontrado":
                info[key] = value
        
        # Se o método regex não funcionou bem, tenta método alternativo (linha por linha com fuzzy matching)
        if not any(info.values()):
            print(f"   ℹ️ Método regex retornou vazio, tentando parse linha-por-linha...")
            
            lines = section_text.split('\n')
            current_key = None
            current_value = []
            
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                
                # Verifica se linha começa com uma chave conhecida
                found_key = False
                for valid_key in chaves_validas:
                    if line.lower().startswith(valid_key + ':'):
                        # Salva valor anterior
                        if current_key and current_value:
                            info[current_key] = ' '.join(current_value).strip()
                        
                        # Extrai novo key/value
                        parts = line.split(':', 1)
                        current_key = parts[0].strip().lower()
                        current_value = [parts[1].strip()] if len(parts) > 1 else []
                        found_key = True
                        break
                
                if not found_key and current_key:
                    # Continuação de valor multi-linha
                    current_value.append(line)
            
            # Salva último valor
            if current_key and current_value:
                info[current_key] = ' '.join(current_value).strip()
        
        # Remove valores vazios ou inválidos
        info = {k: v for k, v in info.items() if v and v.lower() != "não encontrado" and len(str(v)) > 2}
        
        return info if info else None
        
    except Exception as e:
        print(f"   ❌ Erro ao fazer parse: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return None

def extract_info_from_agent_history(result_text):
    """Extrai informações profissionais do histórico do agente"""
    try:
        print(f"\n📋 ANALISANDO HISTÓRICO DO AGENTE...")
        print(f"   Tamanho do texto: {len(result_text)} chars")
        
        info = {
            "nome": None,
            "cargo": None,
            "empresa": None,
            "localização": None,
            "área": None,
            "formação": None,
            "histórico": [],
            "certificações": [],
            "impacto": None,
            "redes_analisadas": [],
            "resumo": None,
            "conclusões": None
        }
        
        # Procura pela seção RESULTADO_ANALISE
        if "RESULTADO_ANALISE:" in result_text:
            print(f"   ✅ Encontrada seção RESULTADO_ANALISE")
            start_idx = result_text.find("RESULTADO_ANALISE:")
            end_idx = result_text.find("FIM_RESULTADO", start_idx)
            
            if end_idx == -1:
                end_idx = len(result_text)
            
            section = result_text[start_idx:end_idx]
            print(f"   📄 Seção contém {len(section)} chars")
            
            # Parse linha por linha
            lines = section.split('\n')
            for line in lines:
                if ':' in line and len(line.strip()) > 3:
                    parts = line.split(':', 1)
                    if len(parts) == 2:
                        key = parts[0].strip().lower()
                        value = parts[1].strip()
                        
                        if not value or value == "não encontrado":
                            continue
                        
                        if key == "nome" and value and len(value) < 100:
                            info["nome"] = value
                            print(f"   ✓ Nome: {value}")
                        elif key == "cargo" and value and len(value) < 100:
                            info["cargo"] = value
                            print(f"   ✓ Cargo: {value}")
                        elif key == "empresa" and value and len(value) < 100:
                            info["empresa"] = value
                            print(f"   ✓ Empresa: {value}")
                        elif key == "localização" and value and len(value) < 100:
                            info["localização"] = value
                            print(f"   ✓ Localização: {value}")
                        elif key == "área" and value and len(value) < 200:
                            info["área"] = value
                            print(f"   ✓ Área: {value[:50]}...")
                        elif key == "formação" and value and len(value) < 200:
                            info["formação"] = value
                            print(f"   ✓ Formação: {value[:50]}...")
                        elif key == "impacto" and value and len(value) < 500:
                            info["impacto"] = value
                            print(f"   ✓ Impacto: {value[:50]}...")
                        elif key == "resumo" and value and len(value) < 500:
                            info["resumo"] = value
                            print(f"   ✓ Resumo: {value[:50]}...")
                        elif key == "conclusões" and value and len(value) < 500:
                            info["conclusões"] = value
                            print(f"   ✓ Conclusões: {value[:50]}...")
                        elif key == "redes_analisadas" and value:
                            redes = [r.strip() for r in value.split(',') if r.strip()]
                            if redes:
                                info["redes_analisadas"] = redes
                                print(f"   ✓ Redes: {redes}")
                        elif key == "histórico" and value and len(value) < 300:
                            info["histórico"] = [{"experiência": value}]
                            print(f"   ✓ Histórico: {value[:50]}...")
                        elif key == "certificações" and value and len(value) < 300:
                            info["certificações"] = [{"nome": value}]
                            print(f"   ✓ Certificações: {value[:50]}...")
            
            return info if any(info.values()) else None
        
        # Se não encontrou seção estruturada, tenta extrair de outras formas
        print(f"   ℹ️ Seção RESULTADO_ANALISE não encontrada")
        
        # Extrai URLs visitadas (redes analisadas)
        if "linkedin.com" in result_text.lower():
            info["redes_analisadas"].append("LinkedIn")
        if "github.com" in result_text.lower():
            info["redes_analisadas"].append("GitHub")
        
        # Procura por padrões simples
        import re
        
        # Padrões para cargo
        cargo_pattern = r'(?:Senior|Junior|Mid-level|Manager|Lead|Developer|Engineer|Analyst|Designer|Architect|Developer|DevOps|Data Scientist|Product|Project)\s+(?:Software|Frontend|Backend|Full[- ]?Stack|Web|Mobile|Cloud|Data|ML|QA)?[^,\n]+'
        match = re.search(cargo_pattern, result_text, re.IGNORECASE)
        if match and not info["cargo"]:
            value = match.group(0).strip()
            if len(value) < 100:
                info["cargo"] = value
                print(f"   ✓ Cargo (padrão): {value}")
        
        # Padrões para empresa
        empresas = r'(?:Google|Microsoft|Apple|Amazon|Meta|Facebook|LinkedIn|GitHub|IBM|Oracle|Accenture|Deloitte|PwC|EY|Capgemini|Cognizant|Infosys|TCS|Wipro|HCL)'
        match = re.search(empresas, result_text, re.IGNORECASE)
        if match and not info["empresa"]:
            value = match.group(0).strip()
            info["empresa"] = value
            print(f"   ✓ Empresa (padrão): {value}")
        
        # Padrões para localização
        cidades = r'(?:São Paulo|Rio de Janeiro|Belo Horizonte|Brasília|Salvador|Recife|Porto Alegre|Curitiba|Manaus|Fortaleza|São Luís|Maceió|João Pessoa|Natal|Teresina|Campo Grande|Aracaju|Palmas|New York|San Francisco|London|Toronto|Vancouver|Sydney|Toronto)'
        match = re.search(cidades, result_text, re.IGNORECASE)
        if match and not info["localização"]:
            value = match.group(0).strip()
            info["localização"] = value
            print(f"   ✓ Localização (padrão): {value}")
        
        return info if any(info.values()) else None
        
    except Exception as e:
        print(f"❌ Erro ao extrair info do histórico: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return None

def extract_json_from_text(text):
    """Extrai JSON válido de um texto que pode conter outras informações"""
    try:
        # Primeiro tenta extrair Final Result e fazer parse
        final_result = extract_final_result(text)
        if final_result:
            print(f"✅ Seção Final Result encontrada, parseando...")
            parsed = parse_resultado_analise(final_result)
            if parsed and isinstance(parsed, dict):
                print(f"✅ RESULTADO_ANALISE parseado com sucesso")
                return parsed
        
        # Se não encontrou Final Result, tenta extrair o primeiro JSON válido encontrado
        # Procura pelo primeiro {
        start_idx = text.find('{')
        if start_idx == -1:
            print(f"❌ Nenhum {{ encontrado no texto")
            print(f"🔄 Tentando extrair informações do histórico do agente...")
            
            # Se não encontrou JSON, tenta extrair do histórico do agente
            history_info = extract_info_from_agent_history(text)
            if history_info and isinstance(history_info, dict):
                print(f"✅ Informações extraídas do histórico do agente")
                return history_info
            
            return None
        
        # Conta braces para encontrar o fim do JSON
        brace_count = 0
        end_idx = -1
        
        for i in range(start_idx, len(text)):
            if text[i] == '{':
                brace_count += 1
            elif text[i] == '}':
                brace_count -= 1
                if brace_count == 0:
                    end_idx = i
                    break
        
        if end_idx == -1:
            print(f"❌ Não foi possível encontrar o }} correspondente")
            print(f"🔄 Tentando extrair informações do histórico do agente...")
            
            # Se não conseguiu parsear JSON, tenta do histórico
            history_info = extract_info_from_agent_history(text)
            if history_info and isinstance(history_info, dict):
                print(f"✅ Informações extraídas do histórico do agente")
                return history_info
            
            return None
        
        json_str = text[start_idx:end_idx + 1]
        
        try:
            parsed = json.loads(json_str)
            if isinstance(parsed, dict):
                print(f"✅ JSON extraído com sucesso. Campos: {list(parsed.keys())}")
                return parsed
        except json.JSONDecodeError as e:
            print(f"❌ Erro ao fazer parse JSON: {e}")
            print(f"🔄 Tentando extrair informações do histórico do agente...")
            
            # Se não conseguiu parsear, tenta do histórico
            history_info = extract_info_from_agent_history(text)
            if history_info and isinstance(history_info, dict):
                print(f"✅ Informações extraídas do histórico do agente")
                return history_info
            
            print(f"JSON string (primeiros 500 chars): {json_str[:500]}")
            return None
        
        return None
        
    except Exception as e:
        print(f"❌ Erro ao extrair JSON: {e}")
        return None

@app.route('/')
def index():
    """Página inicial"""
    return render_template('index.html')

@app.route('/api/execute', methods=['POST'])
def execute_task():
    """Executa uma tarefa de monitoramento de ex-aluno"""
    data = request.json
    
    # Dados do ex-aluno
    student_name = data.get('student_name', '')
    student_email = data.get('student_email', '')
    graduation_year = data.get('graduation_year', '')
    course = data.get('course', '')
    social_networks = data.get('social_networks', [])
    network_urls = data.get('network_urls', {})
    
    if not student_name or not social_networks:
        return jsonify({'error': 'Nome do aluno e redes sociais são obrigatórios'}), 400
    
    if task_status['running']:
        return jsonify({'error': 'Uma análise já está em execução'}), 409
    
    # Constrói a lista de redes sociais com URLs
    networks_info = []
    for network in social_networks:
        if network in network_urls:
            networks_info.append(f"{network}: {network_urls[network]}")
        else:
            networks_info.append(network)
    
    networks_str = '\n'.join(networks_info)
    
    # Constrói tarefa personalizada
    task = f"""
    Busque informações públicas sobre {student_name} nos seguintes perfis/redes sociais:
    
    {networks_str}
    
    Dados do aluno:
    - Nome: {student_name}
    - Email: {student_email}
    - Ano de Graduação: {graduation_year}
    - Curso: {course}
    
    IMPORTANTE: Use as URLs fornecidas para acessar os perfis específicos.
    
    Extraia informações sobre:
    1. Cargo atual e empresa
    2. Histórico profissional desde a graduação
    3. Área de atuação
    4. Localização geográfica
    5. Atividades profissionais relevantes
    6. Educação continuada ou certificações
    
    Forneça uma análise do impacto da graduação em sua carreira.
    """
    
    student_info = {
        'name': student_name,
        'email': student_email,
        'graduation_year': graduation_year,
        'course': course,
        'social_networks': social_networks,
        'network_urls': network_urls
    }
    
    # Inicia o agente em uma thread separada
    timestamp_inicio = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n{'='*80}")
    print(f"📡 REQUISIÇÃO RECEBIDA - {timestamp_inicio}")
    print(f"Aluno: {student_name}")
    print(f"Redes: {', '.join(social_networks)}")
    print(f"{'='*80}\n")
    
    thread = run_agent_task(task, student_info)
    
    return jsonify({'message': 'Análise de perfil iniciada', 'student': student_name})

@app.route('/api/status', methods=['GET'])
def get_status():
    """Retorna o status atual da tarefa"""
    response = {
        'running': task_status.get('running', False),
        'progress': task_status.get('progress', 'Aguardando análise...'),
        'extracted_content': task_status.get('extracted_content'),
        'error': task_status.get('error'),
        'student_data': task_status.get('student_data', {})
    }
    print(f"[DEBUG] /api/status chamado - Response: {response}")
    return jsonify(response)

@app.route('/api/clear', methods=['POST'])
def clear_status():
    """Limpa o status"""
    global task_status
    task_status = {
        'running': False,
        'progress': '',
        'extracted_content': None,
        'error': None,
        'student_data': {}
    }
    return jsonify({'message': 'Status limpo'})

def load_students():
    """Carrega lista de alunos salvos"""
    try:
        if STUDENTS_FILE.exists():
            with open(STUDENTS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
    except Exception as e:
        print(f"❌ Erro ao carregar alunos: {e}")
    return []

def save_students(students):
    """Salva lista de alunos"""
    try:
        with open(STUDENTS_FILE, 'w', encoding='utf-8') as f:
            json.dump(students, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        print(f"❌ Erro ao salvar alunos: {e}")
        return False

@app.route('/api/save', methods=['POST'])
def save_student():
    """Salva as informações extraídas de um aluno"""
    try:
        data = request.get_json()
        
        # Valida dados obrigatórios
        if not data.get('student_name'):
            return jsonify({'success': False, 'message': 'Nome do aluno é obrigatório'}), 400
        
        if not data.get('extracted_content'):
            return jsonify({'success': False, 'message': 'Nenhuma informação foi extraída ainda'}), 400
        
        # Limpa \n e espaços extras dos valores extraídos
        extracted = data.get('extracted_content', {})
        if isinstance(extracted, dict):
            for key, value in extracted.items():
                if isinstance(value, str):
                    value = value.replace('\\\\n', '').replace('\\n', '').strip()
                    extracted[key] = value

        # 👇 NOVO: Chama a função de enriquecimento AQUI, antes de salvar no banco/arquivo
        graduation_year = data.get('graduation_year', '')
        extracted = enriquecer_dados_perfil(extracted, graduation_year)
        
        # Cria registro do aluno (continua normal)
        student_record = {
            'id': int(datetime.now().timestamp() * 1000),  # ID único baseado em timestamp
            'student_name': data.get('student_name'),
            'student_email': data.get('student_email'),
            'graduation_year': data.get('graduation_year'),
            'course': data.get('course'),
            'extracted_content': extracted,
            'networks': data.get('networks', []),
            'network_urls': data.get('network_urls', {}),
            'saved_at': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        
        # Carrega alunos existentes
        students = load_students()
        
        # Verifica se aluno já existe
        existing_index = next((i for i, s in enumerate(students) if s['student_name'].lower() == student_record['student_name'].lower()), None)
        
        if existing_index is not None:
            # Atualiza registro existente
            students[existing_index] = student_record
            message = f"✅ Informações de {student_record['student_name']} atualizadas com sucesso!"
        else:
            # Adiciona novo registro
            students.append(student_record)
            message = f"✅ Informações de {student_record['student_name']} salvas com sucesso!"
        
        # Salva arquivo
        if save_students(students):
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            print(f"\n{message} - {timestamp}")
            print(f"Total de alunos salvos: {len(students)}")
            
            return jsonify({
                'success': True,
                'message': message,
                'total_students': len(students)
            }), 200
        else:
            return jsonify({'success': False, 'message': 'Erro ao salvar dados'}), 500
            
    except Exception as e:
        print(f"❌ Erro no /api/save: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': f'Erro: {str(e)}'}), 500

@app.route('/api/students', methods=['GET'])
def get_students():
    """Retorna lista de alunos salvos"""
    try:
        students = load_students()
        return jsonify({
            'success': True,
            'students': students,
            'total': len(students)
        }), 200
    except Exception as e:
        print(f"❌ Erro no /api/students: {e}")
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/students/<student_id>', methods=['GET'])
def get_student(student_id):
    """Retorna um aluno específico pelo ID"""
    try:
        student_id = int(student_id)
        students = load_students()
        student = next((s for s in students if s['id'] == student_id), None)
        if student:
            return jsonify({'success': True, 'student': student}), 200
        else:
            return jsonify({'success': False, 'message': 'Aluno não encontrado'}), 404
    except Exception as e:
        print(f"❌ Erro no GET /api/students/<id>: {e}")
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/students/<student_id>', methods=['DELETE'])
def delete_student(student_id):
    """Deleta um aluno salvo"""
    try:
        student_id = int(student_id)
        students = load_students()
        
        # Encontra e remove aluno
        students = [s for s in students if s['id'] != student_id]
        
        if save_students(students):
            return jsonify({
                'success': True,
                'message': 'Aluno removido com sucesso',
                'total_students': len(students)
            }), 200
        else:
            return jsonify({'success': False, 'message': 'Erro ao remover aluno'}), 500
    except Exception as e:
        print(f"❌ Erro no DELETE /api/students: {e}")
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/relatorio', methods=['GET'])
def get_relatorio():
    """Retorna métricas para o relatório"""
    try:
        students = load_students()
        
        if not students:
            return jsonify({
                'success': True,
                'total_alunos': 0,
                'mercado_trabalho': 0,
                'com_impacto': 0,
                'areas': [],
                'empresas': [],
                'status': []
            }), 200
        
       # Inicialização das variáveis para contagem
        total_alunos = len(students)
        mercado_trabalho = 0
        com_impacto = 0
        areas_count = {}
        empresas_count = {}
        niveis_count = {}  # <- NOVO
        skills_count = {}  # <- NOVO
        
        for student in students:
            content = student.get('extracted_content', {})
            
            # Conta alunos no mercado
            cargo = content.get('cargo', '').lower()
            empresa = content.get('empresa', '')
            if cargo and cargo != 'não encontrado':
                mercado_trabalho += 1
            
            # Conta com impacto direto
            impacto = content.get('impacto', '')
            if impacto and len(impacto) > 10 and impacto.lower() != 'não encontrado':
                com_impacto += 1
            
            # Conta áreas
            area = content.get('área', 'Não especificada')
            if area and area.lower() != 'não encontrado':
                areas_count[area] = areas_count.get(area, 0) + 1
            
            # Conta empresas
            if empresa and empresa.lower() != 'não encontrado':
                empresas_count[empresa] = empresas_count.get(empresa, 0) + 1

            # Conta senioridade (NOVO)
            nivel = content.get('nivel_carreira', 'Não Identificado')
            niveis_count[nivel] = niveis_count.get(nivel, 0) + 1
            
            # Conta Skills (NOVO)
            skills = content.get('skills_detectadas', [])
            for skill in skills:
                skills_count[skill] = skills_count.get(skill, 0) + 1
        
        # Prepara dados para gráficos
        areas_sorted = sorted(areas_count.items(), key=lambda x: x[1], reverse=True)
        empresas_sorted = sorted(empresas_count.items(), key=lambda x: x[1], reverse=True)[:10]
        niveis_sorted = sorted(niveis_count.items(), key=lambda x: x[1], reverse=True) # Ordena do maior pro menor
        skills_sorted = sorted(skills_count.items(), key=lambda x: x[1], reverse=True)[:15] # Top 15 skills para não quebrar o layout do gráfico
        
        return jsonify({
            'success': True,
            'total_alunos': total_alunos,
            'mercado_trabalho': mercado_trabalho,
            'mercado_percent': round((mercado_trabalho / total_alunos * 100) if total_alunos > 0 else 0),
            'com_impacto': com_impacto,
            'impacto_percent': round((com_impacto / total_alunos * 100) if total_alunos > 0 else 0),
            'total_areas': len(areas_count),
            'areas': [{'area': a, 'count': c} for a, c in areas_sorted],
            'empresas': [{'empresa': e, 'count': c} for e, c in empresas_sorted],
            'niveis': [{'nivel': n, 'count': c} for n, c in niveis_sorted], # <- NOVO RETORNO
            'skills': [{'skill': s, 'count': c} for s, c in skills_sorted], # <- NOVO RETORNO
            'status': [
                {'status': 'No Mercado', 'count': mercado_trabalho},
                {'status': 'Sem Informação', 'count': total_alunos - mercado_trabalho}
            ]
        }), 200
        
    except Exception as e:
        print(f"❌ Erro no /api/relatorio: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)
