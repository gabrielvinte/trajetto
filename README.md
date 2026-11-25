# Trajetto

Plataforma institucional do CEST para acompanhar trajetórias profissionais de egressos. Backend Flask, interface React/TypeScript e autenticação exclusivamente pela conta Google.

## Executar localmente

Python 3.12 e Node 22 ou superior. As dependências Python verificadas estão em `requirements.lock`; as da interface, em `frontend/package-lock.json`.

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install --upgrade pip==26.3
.venv/Scripts/python.exe -m pip install -r requirements.lock
npm --prefix frontend ci
npm --prefix frontend run build
.venv/Scripts/python.exe app.py
```

Abra [http://127.0.0.1:5000](http://127.0.0.1:5000). O comando usa Waitress restrito ao próprio computador, sem depurador interativo ou registro de URLs de callback. A interface compilada já fica em `static/react`. Para alterar a interface com recarga automática, execute `npm --prefix frontend run dev` em outro terminal.

## Ativar o acesso Google

A conta proprietária desta instalação é **gabriel.moreira.oliveira@cest.edu.br**. Nenhuma conta desconhecida recebe acesso automaticamente.

1. No [Google Cloud Console](https://console.cloud.google.com/auth/clients), configure a tela de consentimento e um cliente OAuth do tipo **Aplicativo da Web**. Se o aplicativo estiver em teste, autorize a conta proprietária como usuário de teste ou configure o público interno do Workspace.
2. Cadastre este URI de redirecionamento exatamente: `http://127.0.0.1:5000/api/auth/google/callback`.
3. Preencha no `.env` local, sem compartilhar o segredo:

```dotenv
APP_ENV=development
PUBLIC_ORIGIN=http://127.0.0.1:5000
GOOGLE_OWNER_EMAIL=gabriel.moreira.oliveira@cest.edu.br
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
SESSION_COOKIE_SECURE=false
```

4. Reinicie o servidor e clique em **Continuar com o Google**. A senha é informada apenas ao Google. Em uma instalação nova, somente o e-mail proprietário configurado pode ativar a primeira conta.

O sistema aceita Gmail e Google Workspace com e-mail verificado. Contas Google criadas com e-mails externos sem Workspace não são vinculadas automaticamente, pois a titularidade desse endereço pode mudar fora do Google. O identificador estável `sub` vincula cada identidade depois do primeiro acesso autorizado.

Em **Usuários e cargos**, o proprietário cadastra o e-mail exato da conta Google e define as permissões. Não existe senha temporária, cadastro público, login de demonstração ou acesso direto alternativo. Alterações de cargo e suspensão encerram as sessões da pessoa; mudanças nas permissões do cargo valem em cada requisição.

### Migração e recuperação local

A migração preserva usuários, cargos e auditoria, remove as colunas de senha e encerra sessões antigas. Esta instalação recebeu um backup anterior à migração em `data/backups/`. Mantenha esse backup protegido, pois contém dados da versão anterior.

Para provisionar o primeiro proprietário sem iniciar o navegador:

```powershell
.venv/Scripts/python.exe manage.py authorize-owner --email conta@instituicao.edu.br
```

Para recuperar ou transferir o vínculo do proprietário, o responsável com acesso ao servidor pode executar:

```powershell
.venv/Scripts/python.exe manage.py rebind-owner --email conta@instituicao.edu.br
```

Esse comando encerra as sessões da conta e exige uma nova autenticação Google. Ele não cria um login alternativo. Depois de uma transferência, atualize também `GOOGLE_OWNER_EMAIL` no ambiente.

## Configurar as análises

Configure `IFLOW_WEBHOOK_URL`, `IFLOW_API_KEY`, `IFLOW_SECRET`, `IFLOW_APPLICATION_NAME` e `IFLOW_PROVIDER` no `.env`. Em desenvolvimento no próprio PC, `IFLOW_ALLOW_LOCAL_HTTP=true` habilita a conexão HTTP direta com o agente em um IPv4 privado ou de loopback. Esse tráfego circula sem criptografia. Em produção, configure o webhook por HTTPS com um certificado confiável. Depois de alterar a configuração, valide a integração com `diagnostico.py --testar-agente` e reinicie o Trajetto.

LinkedIn utiliza `LINKDAPI_KEY`. GitHub e ORCID têm credenciais opcionais. O ScriptLattes permanece em `integrations/scriptLattes`; ele é necessário para a coleta do Lattes. O prompt está em `backend/prompts/analysis.txt`; a validação dos resultados está em `backend/analysis.py`.

O relatório de acompanhamento organiza as evidências de continuidade na vida acadêmica, inserção profissional e relação entre a atuação e a formação recebida. Os totais são calculados no recorte selecionado por curso e ano de formação. Trabalho por conta própria com evidência de atividade atual entra em atuação profissional. A continuidade acadêmica agregada utiliza o campo estruturado das análises, preenchido a partir dos estudos posteriores documentados nas fontes. [Instrumento de Avaliação Institucional Externa do Inep, indicador 3.7](https://download.inep.gov.br/educacao_superior/avaliacao_institucional/instrumentos/2017/IES_recredenciamento.pdf)

O Trajetto fornece evidências para a autoavaliação institucional conduzida pela CPA. [Lei nº 10.861/2004, arts. 3º e 11](https://legis.senado.gov.br/norma/552737/publicacao/35992571)

A base local usa `data/alunos_local.json` com gravação atômica e bloqueio entre processos. Supabase é opcional e exige configuração e política de acesso próprias. Quando a base compartilhada falha, a interface informa que exibe a cópia local; os conjuntos não são somados.

As novas coletas guardam o JSON original do ScriptLattes e os dados recebidos da LinkdAPI na cópia local. O agente recebe uma seleção do Lattes para limitar o tamanho do prompt. Ao reabrir um relatório compartilhado, a aplicação recupera as fontes da cópia local quando ela corresponde à mesma versão. Para disponibilizar as fontes entre instalações, confirme que as políticas de acesso à tabela protegem esses dados, adicione uma coluna `raw_data jsonb` à tabela configurada e defina `SUPABASE_STORE_RAW_DATA=true` no servidor. A opção é desativada por padrão e vale para os próximos salvamentos. Relatórios antigos que perderam dados antes de salvar precisam de nova coleta para recuperar esses campos.

As análises integram os dados verificáveis do acompanhamento a um relatório descritivo, com detalhes de atuação, trajetória, formação e registro profissional. Fontes e evidências ficam reunidas no apêndice. Perguntas de opinião e intenção ficam fora da análise automática. Veja os [critérios de acompanhamento](docs/ACOMPANHAMENTO.md), incluindo os limites dos dados públicos e a atualização de análises anteriores.

## Verificar

```powershell
.venv/Scripts/python.exe diagnostico.py
.venv/Scripts/python.exe -m unittest discover -s tests -v
npm --prefix frontend run build
npm --prefix frontend audit
```

Para desenvolvimento, instale `requirements-dev.txt` e execute `ruff check .`, `ruff format --check .` e `pip-audit --disable-pip --no-deps -r requirements.lock`. As verificações de dependências refletem os avisos conhecidos na data da consulta e devem ser repetidas regularmente.

O diagnóstico padrão não chama serviços externos nem mostra credenciais. `diagnostico.py --testar-agente` envia dados fictícios ao agente configurado.

## Publicação

Para acesso apenas por outros computadores da instituição, veja [publicação na rede local](docs/REDE_LOCAL.md). O comando `serve_lan.py` prepara HTTPS direto, mantendo o login Google e as permissões existentes. A ativação depende do nome DNS, certificado confiável e firewall configurados pelo TI.

Ainda não há domínio de produção. Antes da publicação, configure `APP_ENV=production`, uma `PUBLIC_ORIGIN` HTTPS, `SESSION_COOKIE_SECURE=true` e `FLASK_DEBUG=false`. Cadastre no Google o callback do domínio definitivo e substitua o endereço local. Restrinja o acesso ao `.env` e à pasta `data` à conta que executa o serviço.

Use um único processo Waitress com múltiplas threads, por exemplo:

```powershell
.venv/Scripts/waitress-serve.exe --host=127.0.0.1 --port=5000 --threads=8 app:app
```

Disponibilize-o atrás de um proxy HTTPS que preserve o cabeçalho Host. Se o proxy estiver no mesmo computador, configure no Waitress `--trusted-proxy=127.0.0.1 --trusted-proxy-headers=x-forwarded-proto`. Não confie em proxies arbitrários. O processo local deve continuar restrito ao loopback.

As análises em andamento ficam na memória desse processo e expiram uma hora após o término. Reinícios interrompem trabalhos não salvos. Múltiplos servidores ou processos exigem uma fila persistente e armazenamento compartilhado de trabalhos antes de escalar. Faça backups e teste a restauração de `data/access.sqlite3`, `data/.session-secret` e da base de egressos. Não publique dados, backups ou arquivos de ambiente.

Veja [arquitetura](docs/ARQUITETURA.md) e [segurança e limites operacionais](docs/SEGURANCA.md).
