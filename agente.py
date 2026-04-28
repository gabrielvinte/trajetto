import requests
import json
import time

# URL da aplicação Flask
BASE_URL = "http://localhost:5000"

def testar_api():
    """Testa a API de análise"""
    
    print("\n" + "="*80)
    print("🚀 TESTANDO API DE ANÁLISE DE PERFIL")
    print("="*80 + "\n")
    
    # Dados para teste
    payload = {
        "student_name": "João Silva",
        "student_email": "joao@example.com",
        "graduation_year": "2020",
        "course": "Engenharia de Software",
        "social_networks": ["LinkedIn", "GitHub"],
        "network_urls": {
            "LinkedIn": "https://linkedin.com/in/joaosilva",
            "GitHub": "https://github.com/joaosilva"
        }
    }
    
    print("📤 Enviando requisição...")
    print(f"   Nome: {payload['student_name']}")
    print(f"   Redes: {', '.join(payload['social_networks'])}\n")
    
    try:
        # Faz a requisição de análise
        response = requests.post(
            f"{BASE_URL}/api/execute",
            json=payload,
            headers={"Content-Type": "application/json"}
        )
        
        print(f"✅ Requisição enviada: {response.status_code}\n")
        
        # Aguarda a conclusão
        print("⏳ Aguardando análise (máx 5 minutos)...")
        tempo_inicio = time.time()
        timeout = 300  # 5 minutos
        
        while True:
            status_response = requests.get(f"{BASE_URL}/api/status")
            status = status_response.json()
            
            tempo_decorrido = time.time() - tempo_inicio
            minutos = int(tempo_decorrido // 60)
            segundos = int(tempo_decorrido % 60)
            
            print(f"\n[{minutos:02d}:{segundos:02d}] Status: {status.get('progress', 'N/A')}")
            
            if not status.get('running'):
                # Análise concluída
                if status.get('extracted_content'):
                    print(f"\n{'='*80}")
                    print("✅ ANÁLISE CONCLUÍDA COM SUCESSO!")
                    print(f"{'='*80}\n")
                    
                    content = status['extracted_content']
                    print(json.dumps(content, indent=2, ensure_ascii=False))
                else:
                    print(f"\n{'='*80}")
                    print(f"❌ ERRO: {status.get('error', 'Erro desconhecido')}")
                    print(f"{'='*80}\n")
                break
            
            if tempo_decorrido > timeout:
                print(f"\n❌ TIMEOUT: Análise excedeu {timeout/60:.0f} minutos")
                break
            
            time.sleep(2)  # Aguarda 2 segundos antes de próxima verificação
    
    except Exception as e:
        print(f"❌ ERRO: {e}")

if __name__ == "__main__":
    testar_api()

