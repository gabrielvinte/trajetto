# Farejador - Monitor de Impacto Profissional

Uma aplicação web Flask que utiliza inteligência artificial para monitorar redes sociais de ex-alunos e analisar o impacto da graduação em suas trajetórias profissionais.

## 🎯 Objetivo

Medir e analisar o impacto da formação profissional na vida dos ex-alunos através da coleta e análise de informações públicas disponíveis em redes sociais e plataformas profissionais.

## 📋 Funcionalidades

- 🔍 Monitoramento de múltiplas redes sociais (LinkedIn, GitHub, Twitter, etc.)
- 📊 Extração de dados profissionais públicos
- 💼 Análise de trajetória profissional desde a graduação
- 🤖 Agente inteligente alimentado por Google Gemini Flash
- 📈 Avaliação do impacto da formação na carreira
- ⚡ Análise em tempo real com feedback ao vivo
- 📱 Interface responsiva (mobile-friendly)

## 🔧 Dados Coletados

A aplicação extrai informações estruturadas como:

- **Cargo Atual**: Posição profissional atual
- **Empresa**: Organização empregadora
- **Histórico Profissional**: Evolução de carreira desde a graduação
- **Área de Atuação**: Campo profissional/especialização
- **Localização**: Localização geográfica
- **Educação Continuada**: Cursos, certificações, pós-graduação
- **Atividades Profissionais**: Projetos, publicações, contribuições relevantes

## 📁 Estrutura do Projeto

```
farejador-cest/
├── app.py                 # Aplicação Flask principal
├── agente.py             # Script do agente original
├── requirements.txt      # Dependências Python
├── README.md            # Este arquivo
├── templates/
│   └── index.html       # Template HTML com formulário de análise
└── static/
    ├── css/
    │   └── style.css    # Estilos CSS
    └── js/
        └── script.js    # Scripts JavaScript
```

## 🚀 Como Executar

### 1. Instalar dependências

```bash
pip install -r requirements.txt
```

### 2. Configurar variáveis de ambiente

Crie um arquivo `.env` na raiz do projeto:

```
GOOGLE_API_KEY=sua_chave_api_aqui
```

### 3. Executar a aplicação

```bash
python app.py
```

A aplicação estará disponível em: `http://localhost:5000`

## 💻 Requisitos

- Python 3.8+
- Chave de API do Google Gemini
- Navegadores modernos (Chrome, Firefox, Edge, Safari)

## 🔌 API Endpoints

### `POST /api/execute`
Inicia análise de um ex-aluno.

**Request:**
```json
{
    "student_name": "João Silva",
    "student_email": "joao@email.com",
    "graduation_year": "2020",
    "course": "Engenharia de Software",
    "social_networks": ["LinkedIn", "GitHub", "Twitter"]
}
```

**Response:**
```json
{
    "message": "Análise de perfil iniciada",
    "student": "João Silva"
}
```

### `GET /api/status`
Retorna o status atual da análise.

**Response:**
```json
{
    "running": false,
    "progress": "Análise concluída com sucesso!",
    "result": "...",
    "analysis": {...},
    "error": null,
    "student_data": {...}
}
```

### `POST /api/clear`
Limpa o status e reseta a aplicação.

**Response:**
```json
{
    "message": "Status limpo"
}
```

## 🎨 Interface

- **Formulário de Análise**: Preencha dados do ex-aluno
  - Nome (obrigatório)
  - Email
  - Ano de Graduação
  - Curso/Programa
  - Seleção de redes sociais para monitorar

- **Monitor de Status**: Acompanhe a análise em tempo real
  - Estado da análise
  - Progresso da execução

- **Dados Extraídos**: Visualize dados estruturados
  - Informações profissionais formatadas em JSON
  
- **Resultado Completo**: Análise detalhada
  - Texto completo da análise
  - Interpretação do impacto profissional

## 🔐 Segurança

- ✅ Chaves de API armazenadas em variáveis de ambiente
- ✅ Sessões Flask com secret key configurado
- ✅ Validação de entrada de usuário
- ✅ Uso exclusivo de dados públicos
- ✅ Conformidade com políticas de privacidade das redes sociais

## 📝 Notas Importantes

- A aplicação respeita os termos de serviço das redes sociais monitoradas
- Apenas informações **publicamente visíveis** são coletadas
- A execução ocorre em threads separadas para não bloquear a interface
- O polling verifica o status a cada 1 segundo
- Análises longas são exibidas em containers scrolláveis
- Os dados são armazenados apenas durante a sessão

## 🤝 Contribuindo

Sinta-se à vontade para fazer sugestões e contribuições!

## 📄 Licença

MIT License

## 👥 Autores

Desenvolvido para análise de impacto profissional de ex-alunos.

"# Farejador-cest" 
