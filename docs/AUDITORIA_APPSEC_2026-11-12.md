# Auditoria AppSec do Trajetto — 12/11/2026

## 1. RESUMO DAS FALHAS CORRIGIDAS

Revisão do código da aplicação, das fronteiras das integrações, das permissões e da integridade de persistência, orientada pelo [OWASP Top 10:2025](https://top10.owasp.org/2025/). As correções foram aplicadas diretamente no projeto. As severidades abaixo expressam impacto e condições observadas no código; não representam certificação, pontuação CVSS calculada ou demonstração de comprometimento do ambiente real.

Nenhuma vulnerabilidade crítica foi confirmada. Foram corrigidos os achados abaixo.

| ID | Severidade | Onde estava | Falha e condição de exploração | Correção aplicada |
|---|---|---|---|---|
| S01 | Alta | `backend/auth.py` | Cargos preservados de versões antigas podiam conter permissões de gestão exclusivas do proprietário. A presença dessas permissões autorizava o acesso às rotas administrativas. | Gestão condicionada ao proprietário ativo; permissões legadas excluídas da projeção pública; identidade e autoridade conferidas novamente no banco antes da alteração. |
| S02 | Alta | `backend/services/linkedin_service.py` | Requisições seguiam redirecionamentos carregando cabeçalhos próprios com a chave da integração. Um redirecionamento controlado pelo provedor ou por seu comprometimento podia expor a chave a outro destino. | Redirecionamentos desativados em perfil, saldo, GitHub e ORCID; respostas 3xx recusadas e conexões fechadas. |
| S03 | Média | `backend/auth.py` | Edição concorrente podia sobrescrever suspensão ou modificar o e-mail após o vínculo de identidade Google, porque a leitura precedia a transação de escrita. | `BEGIN IMMEDIATE` abrange leitura, autorização, validação e escrita. Testes forçam sobreposição entre suspensão, edição e vínculo. |
| S04 | Média | `backend/repositories/aluno_repository.py` | O bloqueio local era liberado durante a sincronização; respostas atrasadas podiam desfazer uma edição ou recriar uma cópia local já excluída. | Bloqueio de mutação cobre o ciclo completo de salvamento/sincronização/exclusão entre processos com o mesmo arquivo local. |
| S05 | Média | `backend/repositories/aluno_repository.py` | `id` e `remote_id` contraditórios podiam associar a alteração ao registro errado. | Consistência das identidades conferida antes de qualquer escrita; homônimos continuam separados. |
| S06 | Média | `backend/repositories/aluno_repository.py` | Resposta vazia podia ser tratada como sincronização ou exclusão concluída. Uma leitura de uma versão antiga após uma atualização sem efeito também produzia falso sucesso. | Inclusão, atualização e exclusão exigem confirmação da própria operação com o ID esperado. Em falhas, o conteúdo local é preservado e a sincronização fica pendente. |
| S07 | Média | `backend/services/aluno_service.py`, `backend/validation.py`, rotas de PDF | O salvamento direto aceitava tipos, listas e links incompatíveis com relatórios e renderização, independentemente da validação do formulário de análise. | Validação de IDs, ano, URLs, fontes e tipos dos campos conhecidos; campos legados adicionais e evidências válidas são preservados. |
| S08 | Média | `backend/__init__.py`, `backend/runtime_security.py` | JSON com campos repetidos, números não finitos ou estrutura excessiva produzia interpretações ambíguas, dados inválidos ou exceções. | Parser recusa duplicatas, `NaN`, infinitos, estouro numérico, profundidade superior a 32 e mais de 100 mil valores; erros retornam 400. Requisições acima do limite mantêm 413. |
| S09 | Média | Integrações, rotas, repositório e logs | Corpos de erro, detalhes de conta, exceções de transporte e caminhos internos podiam chegar às respostas, aos dados coletados ou aos logs. O servidor de desenvolvimento também registrava a URL do callback. | Mensagens públicas controladas; saldo limitado ao valor numérico; logs redigem segredos e callback e mantêm tipo/local da exceção sem mensagem externa bruta; execução local via Waitress sem log de acesso ou depurador. |
| S10 | Média | `backend/services/http_transport.py`, rotas de PDF | Respostas externas eram lidas integralmente; exportações não tinham limite próprio de concorrência ou frequência. Respostas grandes e solicitações repetidas podiam consumir memória e trabalhadores. | Leitura de até 4 MiB descomprimidos, limites de estrutura e fechamento de conexão; PDFs limitados a duas renderizações simultâneas por processo e 20 solicitações por usuário/minuto; entrada do PDF individual limitada a 1 MiB. |
| S11 | Média | `backend/services/github_service.py` | Identificadores contendo caminho, fragmento ou consulta podiam alterar o caminho usado na API. | Extração e validação estrita do nome de usuário e do domínio oficial antes de iniciar rede. |
| S12 | Média | `backend/services/lattes_service.py` | O nome era interpolado no formato de lista do ScriptLattes, que interpreta delimitadores e comentários. | ID com exatamente 16 dígitos, nome sem controles e neutralização dos delimitadores da lista. A execução continua por argumentos, sem shell. |
| S13 | Média | `backend/services/lattes_service.py` | O primeiro JSON encontrado, seu nome ou uma menção textual ao ID podiam ser aceitos como currículo da pessoa solicitada. | Exige `informacoes_pessoais.id_lattes` igual ao ID solicitado; rejeita arquivo inválido, excessivo, link simbólico ou caminho fora da saída temporária. |
| S14 | Média | `integrations/scriptLattes/scriptLattes/baixaLattes.py` | A navegação inicial ao CNPq usava HTTP, permitindo adulteração de conteúdo no transporte. | Pontos iniciais usam HTTPS; antes de executar o script ou aceitar o currículo, o endereço efetivo deve ser HTTPS em uma das origens CNPq autorizadas. Não foi introduzido desvio da validação de certificado. |
| S15 | Média | `backend/security.py` | Um `APP_ENV` digitado incorretamente deixava de ativar as exigências de produção. A origem configurada aceitava algumas formas malformadas. | Ambiente restrito a `development`/`production`; origem recusa controles, credenciais, porta inválida e esquemas incompatíveis. |
| S16 | Média | `backend/auth.py`, `backend/security.py` | `Origin` malformado e token CSRF não ASCII provocavam 500, permitindo repetição de erros e ruído nos logs. | Comparação segura de origens, validação de tipo/tamanho e rejeição controlada com 403. |
| S17 | Média, condicionada à instalação de pacotes | `.venv` / ferramentas de instalação | `pip 24.3.1` tinha avisos conhecidos relacionados à extração de arquivos e caminhos de instalação. A consulta retornou 12 entradas, correspondentes a seis IDs de avisos distintos; isso não equivale a 12 falhas no servidor HTTP. | Atualizado para `pip 26.3`, fixado em `requirements-dev.txt` e no procedimento de instalação. Nova auditoria do ambiente sem avisos conhecidos. |

Melhorias adicionais: criação atômica da chave de sessão entre processos, cópia independente da entrada dos trabalhos, cache temporário por coleta Lattes e retirada de credenciais da aplicação do ambiente do processo coletor. Essas medidas não são apresentadas como novas explorações comprovadas.

### Controles examinados e preservados

| Área | Evidência e resultado |
|---|---|
| Autenticação Google | Validação criptográfica de assinatura, emissor, público, expiração e nonce; PKCE, estado vinculado ao navegador e callback de uso único cobertos por testes. Sem login alternativo. |
| Controle de acesso / IDOR | Usuário não autorizado não acessa análises de outro usuário. Consulta, escrita, exclusão, gestão e exportação continuam exigindo suas permissões. Os registros de egressos pertencem à base institucional compartilhada; acesso de outro usuário autorizado à base não foi classificado indevidamente como IDOR. |
| Injeção SQL/comandos | Consultas SQLite usam parâmetros; entradas de ataque foram testadas sem alterar a consulta. Subprocesso Lattes recebe lista de argumentos, sem shell. Validação de identificadores e delimitadores foi reforçada. |
| XSS e conteúdo PDF | React renderiza os campos examinados como texto; o PDF escapa marcação. Não foi encontrada execução de HTML arbitrário nesses pontos, e nenhuma refatoração visual foi necessária. |
| SSRF e transporte | URLs das integrações principais são fixas ou validadas; redirecionamentos dos clientes HTTP são desativados. A exceção HTTP do iFlow continua restrita ao desenvolvimento e a destino IPv4 privado previamente validado, sem segunda resolução DNS ou proxy. |
| Criptografia/configuração | Produção exige HTTPS, cookies Secure e ausência de debug. O uso local autorizado continua funcionando em `http://127.0.0.1:5000`. |
| Dependências | `pip-audit` do ambiente e `npm audit` do lockfile concluídos sem avisos conhecidos após a correção. |

### Cobertura OWASP

A01: permissões, proprietário, IDOR e isolamento de trabalhos. A02: ambiente, origem, headers e inicialização. A03: dependências e ferramenta de instalação. A04: TLS, cookies e sigilos de integração. A05: SQL, identificadores, delimitadores e conteúdo de saída. A06: limites de recursos e concorrência. A07: OAuth, sessões e revogação. A08: confirmação de gravações, identidade de currículo e consistência local/remota. A09: auditoria existente e proteção de logs. A10: JSON malformado, indisponibilidade, respostas excessivas e falhas de sincronização.

### Limites relevantes

- A revisão verifica código e testes locais; não certifica segurança absoluta nem a configuração de Google Workspace, iFlow, Supabase/RLS, rede ou sistema operacional.
- Os testes de provedores usam respostas simuladas. Não houve análise paga, alteração de egresso real ou ataque aos serviços externos. Os testes de TLS/SSH usam apenas portas temporárias no próprio computador.
- O bloqueio de registros coordena processos que compartilham o mesmo arquivo local. Instalações independentes escrevendo no mesmo Supabase exigem controle transacional no banco. A fila de análises continua exigindo um processo de aplicação.
- O navegador do ScriptLattes ainda é um componente externo. O controle de origem verifica o endereço após a navegação; não substitui isolamento do navegador nem regras de saída da rede. A consulta completa real ao CNPq não foi executada nesta auditoria. Uma integração customizada por `SCRIPTLATTES_DIR` precisa receber as mesmas correções.
- O HTTP de desenvolvimento do iFlow continua sem criptografia por opção explícita já existente. A validação de produção não permite essa exceção. Arquivos locais e backups dependem das permissões e da proteção do disco.
- Não foi feita auditoria completa do código de cada biblioteca de terceiros nem ensaio de carga distribuída. Ausência de avisos de dependências é o resultado da consulta datada, não garantia contra falhas desconhecidas.

## 2. CÓDIGO COMPLETAMENTE REFATORADO

Os arquivos corrigidos estão aplicados no projeto. A entrega em `outputs/appsec-2026-11-12/CODIGO_COMPLETO.md` contém cada arquivo funcional integral, em blocos independentes para copiar, sem omissão de trechos. O pacote `trajetto-appsec-2026-11-12.zip` contém esses arquivos nos caminhos originais, dependências de instalação, documentação, toda a suíte e manifesto SHA-256. Ele é um pacote de atualização deste projeto; não inclui `.env`, base, backups ou credenciais.

Para ativar no próximo início local, use o mesmo comando:

```powershell
.\.venv\Scripts\python.exe app.py
```

O processo em uso pelo usuário não foi reiniciado durante o trabalho. Não é necessário reconstruir a interface para alterações futuras somente no backend; a compilação da interface foi executada nesta verificação.

## 3. SUÍTE DE TESTES DE SEGURANÇA E INTEGRIDADE

Os testes completos estão em `tests/` e em `outputs/appsec-2026-11-12/TESTES_COMPLETOS.md`. As cinco suítes novas cobrem autorização legada, corridas forçadas, injeção, confirmação remota, vazamentos, redirecionamentos, limites de resposta, tipos malformados, JSON hostil, concorrência de PDFs, chave de sessão entre processos e isolamento Lattes. Os testes existentes preservam login, permissões, relatórios, exportação, certificados/cursos complementares, HTTPS e túnel local.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
ruff check .
ruff format --check .
.\.venv\Scripts\python.exe -m pip check
pip-audit --path .venv/Lib/site-packages --progress-spinner off
npm --prefix frontend audit
npm --prefix frontend run build
```

Resultados executados em 12/11/2026:

- **159 testes aprovados**, incluindo 59 novos testes nesta revisão; execução final em 17,658 segundos.
- `ruff check .` aprovado; 57 arquivos examinados pela verificação de formatação.
- `pip check` sem dependências incompatíveis.
- `pip-audit` examinou 74 pacotes instalados e retornou zero avisos conhecidos após a atualização.
- `npm audit` retornou zero avisos; TypeScript e compilação Vite concluídos.
- Busca pelos segredos configurados em 73 arquivos de código/testes/interface compilada sem correspondências. Essa checagem não substitui um inventário de credenciais históricas.

Os relatórios das ferramentas acompanham a entrega. As integrações externas são simuladas, os bancos são temporários e nenhum teste depende de segredo real.
