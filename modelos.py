import os
from openai import OpenAI
from dotenv import load_dotenv

# Carrega a chave do arquivo .env
load_dotenv()

# Inicializa o cliente da OpenAI
client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

print("\n🔍 Modelos GPT disponíveis na sua conta OpenAI:")

try:
    # Puxa a lista completa de modelos da sua conta
    modelos = client.models.list()
    
    # Filtra e exibe apenas os modelos da família GPT
    for model in modelos.data:
        if "gpt" in model.id:
            print(f" - {model.id}")
            
except Exception as e:
    print(f"\n❌ Erro ao acessar a API: {e}")