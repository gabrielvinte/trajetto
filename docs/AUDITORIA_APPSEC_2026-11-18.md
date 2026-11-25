# Revisão de segurança e integridade — 18/11/2026

## Resultado

Não foi confirmado acesso anônimo a dados ou operações de negócio nas rotas
existentes. A instância local em `127.0.0.1:5000` recusou as 20 sondagens de leitura
sem login (GET e HEAD). As correções abaixo estão aplicadas no código; o processo
que já estava aberto não foi reiniciado e precisa carregar a atualização no próximo
início.

A suíte completa passou com **210 testes**, incluindo **12 testes novos** de
autorização. A bateria nova executou **3.938 requisições instrumentadas** e
**3.910 cenários com subTest**, cobrindo as 64 combinações das seis permissões de
negócio. Esses números expressam cobertura local; não são uma certificação nem um
ensaio de carga distribuída.

## Correções

| Situação observada | Alteração | Evidência |
|---|---|---|
| A barreira geral ignorava rotas fora de `/api/`. Uma rota ou alias de negócio criado sem proteção própria nesse espaço ficaria exposto. | Autorização e CSRF passam a usar o endpoint resolvido pelo Flask em toda a aplicação. | Uma rota temporária fora de `/api/` e um alias de salvamento demonstram o comportamento anterior e agora são bloqueados. Nenhuma dessas rotas de sondagem é registrada pela aplicação entregue. |
| Rotas do blueprint `auth` eram dispensadas da política central de permissões depois do login. As rotas administrativas existentes tinham decoradores e continuavam protegidas, mas uma rota nova poderia esquecer esse controle. | Tabela explícita para todas as rotas protegidas, inclusive gestão e logout. Endpoint não classificado recebe 401 sem sessão ou 403 com sessão, inclusive para o proprietário. Os decoradores administrativos existentes são preservados. | A matriz testa a barreira central com handlers sentinela; um endpoint temporário `auth.unclassified` também deve ser negado. Os testes existentes continuam validando os handlers administrativos reais. |
| A regra de `Cache-Control: no-store` dependia do caminho `/api/` ou de conteúdo HTML. Um alias JSON fora desse prefixo poderia escapar da política. | Respostas dinâmicas e erros recebem `no-store`, independentemente do prefixo. | Rotas de sondagem fora de `/api/`, sessões e respostas HTTP reais verificam o cabeçalho. |

Esses achados são lacunas de defesa contra evolução incorreta do código, com
exploração condicionada à introdução de uma rota desprotegida. Não demonstram que
as rotas atuais de gestão permitiam acesso administrativo a uma conta comum.

Arquivos funcionais alterados: `backend/auth.py` e `backend/security.py`.
A regressão permanente está em `tests/test_route_security.py`. As alterações que
já existiam no projeto foram preservadas.

## Rotas públicas revisadas

A lista pública é explícita: página inicial/login, arquivos estáticos da interface,
`GET /health`, `GET /api/auth/session`, `POST /api/auth/google/start` e
`GET /api/auth/google/callback`. A página inicial permite apresentar o login;
os arquivos da interface não contêm a base de egressos.

Sem sessão autenticada, `/api/auth/session` retorna usuário nulo, token CSRF e
indicadores booleanos de disponibilidade. `/health` informa somente aplicação e
estado. A iniciação Google continua exigindo CSRF e origem válida; o callback exige
a transação OAuth válida. Essas exceções não liberam consultas a egressos,
relatórios, PDFs, análises, usuários, cargos ou auditoria.

O teste de inventário falha se aparecer um endpoint não revisado. A política de
permissão também é aplicada a HEAD e OPTIONS; OPTIONS não executa a operação.

## Verificações executadas

- Todos os métodos registrados nas rotas protegidas, incluindo os dois aliases de criação de análise.
- Usuário anônimo, proprietário e todas as 64 combinações de permissões de negócio. Permissões administrativas legadas foram inseridas nos cargos de teste e não concederam gestão.
- Sessões expiradas, revogadas, suspensas ou de usuário excluído; replay após logout; cookies adulterados e sem assinatura.
- CSRF ausente/incorreto/excessivo, origem externa, origem `null` e `Sec-Fetch-Site: cross-site` em cada mutação protegida.
- URLs codificadas, barras repetidas, caminhos incorretos, métodos não suportados e cabeçalhos falsos de identidade, proxy e troca de método.
- Servidor Waitress real em porta temporária de loopback, com bancos descartáveis e acesso anônimo negado em todos os métodos protegidos.
- Suíte existente: tokens Google assinados e adulterados, isolamento de análises por criador, SQL tratado como dados, URLs de perfis/SSRF, JSON hostil, limites de corpo/resposta/PDF, escape de conteúdo e integridade de gravações/exclusões concorrentes entre threads/processos.
- `ruff check .` e `ruff format --check .`: aprovados; `pip check`: sem incompatibilidades; TypeScript e build Vite: aprovados.
- `pip-audit`: **74 pacotes Python**, zero avisos conhecidos. `npm audit`: zero vulnerabilidades conhecidas.
- Busca pelos oito segredos efetivos com tamanho suficiente, incluindo a chave persistida de sessão, nos arquivos do projeto não ignorados: nenhuma correspondência. Valores dos segredos não foram escritos nos relatórios.

Reprodução principal:

```powershell
.venv/Scripts/python.exe -m unittest discover -s tests -v
ruff check .
ruff format --check .
.venv/Scripts/python.exe -m pip check
pip-audit --path .venv/Lib/site-packages --progress-spinner off
npm --prefix frontend audit
npm --prefix frontend run build
```

Os relatórios locais estão em `outputs/appsec-2026-11-18/`, pasta ignorada pelo Git:
`full-suite.log`, `test-summary.json`, `route-after.log`, `live-smoke.json`,
`pip-audit.json`, `npm-audit.json` e `secret-scan.json`. `route-before.log` registra
o ensaio anterior, com handlers sentinela para isolar a barreira central; suas
falhas não equivalem a explorações das rotas reais que já tinham decoradores.

## Limites e ativação

Não foram alterados egressos reais nem enviadas análises a serviços pagos. As
integrações externas foram simuladas na suíte; a sondagem da instância em uso fez
somente leituras sem autenticação. Não houve teste autenticado no Google real,
auditoria de políticas RLS no Supabase ou ensaio contra infraestrutura externa.

O diagnóstico local identificou agente configurado com HTTP de desenvolvimento,
e o servidor de aplicação estava restrito a `127.0.0.1:5000`. A exceção HTTP do
agente mantém os limites de desenvolvimento já existentes. HTTPS, firewall,
permissões dos arquivos, proteção de backups e configurações dos provedores
continuam sendo responsabilidades da implantação.

Reinicie o servidor Trajetto para ativar as alterações de backend. O processo
existente foi preservado para não interromper trabalhos em andamento. Nenhuma
afirmação deste relatório garante ausência de falhas desconhecidas.

Referências de critérios: [autorização da OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html)
e [segurança do Flask](https://flask.palletsprojects.com/en/stable/web-security/).
