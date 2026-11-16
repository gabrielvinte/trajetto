# Arquitetura

O Trajetto mantém duas fronteiras claras: a interface apresenta os dados e o servidor controla identidade, autorização, validação e integrações. A configuração de ambiente prevalece sobre o `.env` local. Credenciais não fazem parte do pacote da interface.

## Organização

- `app.py`: entrada do servidor; `backend/__init__.py`: fábrica da aplicação.
- `config.py`: configuração tipada do ambiente.
- `backend/auth.py`: armazenamento SQLite de usuários, cargos, sessões e auditoria.
- `backend/google_auth.py`: autorização OAuth/OIDC com Google.
- `backend/security.py`: políticas HTTP, origem pública e transporte.
- `backend/validation.py`: validação da entrada de análises.
- `backend/routes/`: contratos HTTP e autorização por operação.
- `backend/services/`: coleta, análise, regras institucionais, relatórios e PDFs.
- `backend/repositories/`: persistência local e integração com Supabase.
- `backend/jobs/`: execução limitada de análises e isolamento por usuário.
- `frontend/src/pages/`: telas e estado; `components/`: componentes visuais; `api/`: comunicação; `types/`: contratos.
- `frontend/index.html`: única origem do HTML. O Vite compila os arquivos em `static/react`, servidos pelo Flask.
- `integrations/scriptLattes/`: integração de terceiros necessária à coleta do Lattes.
- `tests/`: regressões de negócio, autorização, identidade, integrações e persistência.
- `data/`: dados privados e estado operacional; nunca deve ser publicado nem versionado.

## Identidade e autorização

O navegador solicita uma transação com proteção CSRF. O servidor gera state, nonce e PKCE e armazena os valores sensíveis no SQLite, com validade de cinco minutos. No retorno, consome a transação de forma atômica, troca o código e valida criptograficamente o ID token com a biblioteca Google Auth. Tokens do Google não ficam na sessão da aplicação nem são enviados à interface.

Somente contas previamente autorizadas recebem sessão. A única exceção é a primeira conta proprietária, cujo e-mail deve estar definido no ambiente. O vínculo usa `sub` e não pode ser trocado pela tela administrativa. O proprietário controla os cargos; as permissões são conferidas no servidor em cada requisição, com bloqueio por padrão para operações sem regra.

A sessão contém um identificador aleatório, armazenado apenas como hash no banco. Cookies são HttpOnly e SameSite=Lax; Secure e HTTPS são obrigatórios no modo de produção. Sessões têm prazo absoluto no servidor. A interface nunca decide a autorização final.

## Integridade e concorrência

Cada análise pertence ao usuário que a iniciou. Outra pessoa não pode consultá-la pelo identificador, mesmo tendo acesso à função de análise. Há no máximo uma análise ativa por usuário e quatro no processo; resultados concluídos expiram após uma hora. O histórico temporário é limitado.

A base de egressos local mantém bloqueio de arquivo entre processos durante alterações, grava em arquivo temporário, sincroniza o conteúdo e substitui a versão anterior atomicamente. O SQLite usa transações para alterar identidade, consumir transações OAuth e autorizar a primeira conta proprietária. A leitura do Supabase percorre todos os lotes e informa falhas; a cópia local não é somada à compartilhada.

## Indicadores

Relatórios usam toda a base filtrada. A paginação limita a resposta da listagem, e detalhes completos são abertos sob demanda. Emprego, autonomia, desemprego explicitamente informado, ausência de vínculo identificado e informação insuficiente são situações distintas. O estado de execução da análise não é uma categoria de situação profissional. Falta de informação pública não comprova desemprego. A taxa de atuação usa apenas situações confirmadas e aparece junto da cobertura da informação.

## Implantação atual

Um processo Waitress, múltiplas threads, proxy HTTPS em produção e acesso ao servidor restrito ao loopback. A fila de análises é volátil. Escala horizontal e recuperação de trabalhos após reinício dependem da adoção de uma fila persistente; o sistema atual não implementa essas garantias.
