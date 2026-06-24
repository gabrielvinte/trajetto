import os
from google import genai
from dotenv import load_dotenv

# Carrega as chaves do seu arquivo .env
load_dotenv()
client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

print("\n🔍 Modelos disponíveis para a sua chave:")

# Percorre todos os modelos liberados pelo Google
for model in client.models.list():
    # Filtra para mostrar apenas os modelos de IA focados em gerar conteúdo/texto
    if 'generateContent' in model.supported_actions:
        print(f" - {model.name}")