# Segurança

Nenhum sistema oferece segurança absoluta. Os controles abaixo foram implementados e recebem testes automatizados; uma auditoria independente e a configuração da infraestrutura continuam necessárias antes de tratar o ambiente como homologado para produção.

## Controles implementados

- Login Google pelo fluxo Authorization Code, com PKCE S256, state vinculado ao navegador e nonce por transação.
- Transação OAuth expira em cinco minutos e é consumida uma única vez no servidor.
- Assinatura, emissor, público, expiração e tempo de emissão validados com Google Auth; nonce e cliente autorizado também são conferidos.
- E-mail verificado e identidade Gmail/Workspace. Contas externas sem Workspace não recebem vínculo automático por e-mail.
- Acesso limitado aos e-mails autorizados. O vínculo por identificador `sub` impede a substituição por outra identidade com o mesmo e-mail.
- Sem autenticação por senha, credencial padrão ou cadastro público. Migração invalida sessões e remove colunas de senha da base ativa.
- Permissões verificadas em cada operação, inclusive exportações e rotas chamadas diretamente. Cargos editáveis não concedem controle de usuários.
- Sessões revogáveis com identificadores aleatórios e hash no banco. Alterações de cargo, suspensão e recuperação local revogam acessos anteriores.
- CSRF nas operações de escrita, verificação de origem e recusa de requisições marcadas cross-site.
- Origem OAuth fixa na configuração, validação de Host e recusa de cabeçalhos de proxy sem confiança explicitamente configurada.
- Política de conteúdo restringindo scripts à própria aplicação, bloqueio de frames e objetos, política de referência, proteção MIME, cache desativado para HTML e respostas da API.
- Produção exige HTTPS, cookies Secure e depuração desativada; HSTS é aplicado nesse modo.
- Em produção, o agente recebe credenciais por HTTPS com validação de certificado. As requisições têm limite de tempo e redirecionamentos desativados.
- Limites de tamanho de requisição, validação das fontes e limites de login e execução de análises.
- Trabalhos isolados por usuário; limite de concorrência e expiração de resultados temporários.
- Escrita local com bloqueio entre processos, sincronização em disco e substituição atômica.
- Segredos, dados privados, caches e saídas de diagnóstico excluídos do versionamento.
- Gestão de contas e cargos exige proprietário ativo consultado no banco, inclusive diante de permissões herdadas de versões anteriores.
- Edições de usuários são transacionais. Salvamentos, sincronizações e exclusões de egressos são serializados entre processos que compartilham o arquivo local.
- JSON recebido pela API recusa campos duplicados, números não finitos e estruturas excessivas. O salvamento direto valida identidade, tipos e fontes.
- Integrações de perfis recusam redirecionamentos e limitam a leitura a 4 MiB descomprimidos. Falhas externas não são devolvidas com corpos, credenciais ou caminhos internos.
- Exportações têm limite por usuário e duas renderizações simultâneas por processo. O PDF individual enviado pela API aceita até 1 MiB.
- Logs omitem mensagens brutas de exceções externas e redigem segredos configurados e parâmetros do callback OAuth. O servidor local usa Waitress sem depurador interativo.
- O coletor Lattes inicia consultas por HTTPS e recusa resultados fora das origens autorizadas. Cada coleta usa cache temporário próprio, recebe somente variáveis de sistema e exige correspondência exata do identificador no JSON.

## Revisão AppSec de 12/11/2026

A revisão e os testes de ataque estão descritos em [AUDITORIA_APPSEC_2026-11-12.md](AUDITORIA_APPSEC_2026-11-12.md), com severidade, condição de exploração, arquivos afetados e limites de cobertura. O código integral corrigido e os testes foram entregues também em um pacote separado, sem arquivos de ambiente nem dados reais.

## Revisão de rotas de 18/11/2026

A autorização central agora usa endpoints explícitos em toda a aplicação, inclusive fora de `/api/` e dentro do blueprint de autenticação. Rotas sem política são negadas até para o proprietário; rotas administrativas também recebem a conferência central, preservando seus decoradores. Respostas dinâmicas recebem `no-store` independentemente do prefixo da URL. O inventário de rotas, as 64 combinações de permissões e os testes HTTP estão descritos em [AUDITORIA_APPSEC_2026-11-18.md](AUDITORIA_APPSEC_2026-11-18.md). As exceções públicas se limitam à interface de login, arquivos estáticos, bootstrap/OAuth e saúde mínima; elas não autorizam acesso à base.

## Verificações

Os testes de identidade usam tokens RSA assinados e a validação criptográfica real da biblioteca Google Auth. Cobrem assinatura adulterada, emissor/público incorretos, expiração, nonce inválido, identidade não autorizada, callback em outro navegador, repetição de callback e suspensão. O provedor HTTP e os certificados são simulados; credenciais reais e a conta Google da instituição ainda precisam ser validadas no ambiente local.

A auditoria de dependências consulta os avisos conhecidos para as versões fixadas. Um resultado sem avisos não comprova ausência de falhas inéditas. Execute-a novamente ao atualizar dependências e antes de publicar.

## Condições operacionais

- O Client ID e o Client Secret do Google precisam ser configurados; o sistema fica sem login até essa etapa.
- `IFLOW_ALLOW_LOCAL_HTTP=true` é uma opção de desenvolvimento para acesso ao Trajetto pelo próprio PC. O destino do agente deve resolver para IPv4 privado ou de loopback. Nesse modo, a requisição usa o endereço validado diretamente, sem proxy de ambiente, e transporta os dados sem criptografia.
- Não há domínio de produção configurado. É necessário cadastrar o callback definitivo, certificado TLS e proxy de confiança.
- Banco local e arquivos não são criptografados pelo Trajetto. Restrinja as permissões do sistema de arquivos e use proteção de disco e backups conforme a política institucional. Quem administra o servidor pode alterar identidades pela ferramenta local; esse acesso deve ser restrito e auditado.
- Backups da versão anterior podem conter hashes de senha antigos. Restrinja seu acesso e defina retenção apropriada.
- A fila em memória não sobrevive a reinícios e exige um único processo de aplicação. Não há fila distribuída, recuperação de trabalhos ou garantia de alta disponibilidade.
- Limites locais de requisição não substituem controles de tráfego, limitação no proxy e monitoramento contra ataques distribuídos.
- Supabase, Google Workspace, iFlow e ScriptLattes têm configurações, permissões e dependências próprias. Não foram submetidos a uma auditoria externa neste trabalho.
- A autenticação com Google permite utilizar a proteção da conta institucional; exigência de MFA deve ser administrada no Workspace. A aplicação não verifica nem promete MFA para toda conta.
- Dados coletados e conclusões do agente exigem governança institucional, revisão de evidências, finalidade e retenção definidas. O código não determina sozinho a conformidade do tratamento de dados.

## Referências

- [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect)
- [Validação de identidade no servidor](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token)
- [OAuth 2.0 Security Best Current Practice — RFC 9700](https://www.rfc-editor.org/rfc/rfc9700.html)
- [Segurança no Flask](https://flask.palletsprojects.com/en/stable/web-security/)
