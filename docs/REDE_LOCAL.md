# Publicação na rede local

## Teste de desenvolvimento em outro PC

Para usar o retorno local do Google no segundo computador, execute `.\.venv\Scripts\python.exe serve_lan_tunnel.py --bind IP_DO_PC` no computador que hospeda o Trajetto. O comando inicia o aplicativo no loopback e abre um túnel SSH autenticado no IPv4 informado, na porta TCP 5000 por padrão. A porta deve estar acessível pela rede local.

No segundo computador, rode o comando `ssh` exibido no primeiro, confira a impressão digital e digite a senha temporária. Mantenha o terminal aberto e acesse `http://127.0.0.1:5000` no navegador do segundo PC. O retorno do Google e as requisições ao aplicativo passam pelo túnel. Use `Ctrl+C` no computador anfitrião para encerrar o teste.

Para conectar com chave SSH, gere no segundo PC uma chave Ed25519 dedicada em `$env:USERPROFILE\.ssh\trajetto_lan` com `ssh-keygen`. Passe somente o conteúdo de `trajetto_lan.pub` ao iniciar o servidor com `--client-key`. O comando exibido usará essa identidade e o túnel aceitará somente a chave autorizada.

## Situação desta instalação

- Computador: `HUB-91I2`.
- IPv4 atual no Wi-Fi: `172.16.2.214`, obtido por DHCP.
- A conta Windows atual não tem permissão de administrador.
- O login Google está configurado para `http://127.0.0.1:5000/api/auth/google/callback`.
- O acesso pela rede ainda depende de DNS interno, certificado HTTPS e liberação do firewall pelo TI.

O Google exige um nome de domínio para callbacks remotos. Um IP privado ou nome `.local` não substitui esse endereço. O servidor HTTPS está preparado em `serve_lan.py`, sem alterar a configuração de acesso local existente.

## Dados necessários do TI

1. Nome DNS interno para o Trajetto, resolvendo para este computador. Exemplo a ser aprovado pelo TI: `trajetto.cest.edu.br`.
2. Reserva DHCP/IP estável para o computador, ou orientação sobre o endereço definitivo.
3. Certificado válido para esse nome, com a cadeia em PEM e a chave correspondente em PEM. A emissora precisa ser confiável nos computadores que acessarão o sistema. A chave de execução deve estar disponível para o serviço; proteja-a com permissões de arquivo.
4. Liberação de entrada TCP 443 somente na rede local e no perfil de rede institucional. O acesso externo não faz parte desta configuração.

Os arquivos TLS devem ficar em `data/tls/`, que não é versionado. Não envie a chave privada pelo chat ou e-mail. O procedimento não instala autoridades certificadoras nem desativa a verificação de certificados nos PCs.

## Preparar o cliente Google

Após a confirmação do nome, adicione ao cliente OAuth Web existente, no projeto Trajetto, o URI exato:

```text
https://NOME-CONFIRMADO-PELO-TI/api/auth/google/callback
```

O texto acima é um modelo. Substitua-o pelo nome real. Se usar outra porta HTTPS, inclua a porta no endereço e no callback. O callback local pode permanecer cadastrado para desenvolvimento. O e-mail da pessoa que vai acessar precisa estar autorizado em **Usuários e cargos**; a publicação na rede não cria novos acessos.

## Validar e executar

No diretório do projeto, substitua o nome e os caminhos pelos dados entregues pelo TI:

```powershell
.venv/Scripts/python.exe -m pip install -r requirements.lock
.venv/Scripts/python.exe serve_lan.py --hostname NOME-CONFIRMADO-PELO-TI --bind 172.16.2.214 --cert data/tls/fullchain.pem --key data/tls/private.key --check
```

A verificação confere nome, validade e correspondência da chave, sem abrir portas. Ela não comprova a configuração do DNS, a confiança da emissora no outro PC ou o cadastro do callback no Google.

Encerre a instância de desenvolvimento da porta 5000 antes da publicação. As análises usam memória por processo; mantenha uma única instância operacional. Depois, execute o mesmo comando sem `--check`:

```powershell
.venv/Scripts/python.exe serve_lan.py --hostname NOME-CONFIRMADO-PELO-TI --bind 172.16.2.214 --cert data/tls/fullchain.pem --key data/tls/private.key
```

O comando usa um único processo Hypercorn com TLS 1.2 ou superior, cookies Secure, depuração desativada, Host restrito ao domínio e limite de corpo de 8 MiB. Não abre um serviço HTTP separado e não registra URLs de acesso contendo códigos OAuth. A execução termina com `Ctrl+C`; o computador precisa permanecer ligado e conectado para atender os outros PCs.

## Firewall — executar pelo TI como administrador

Com o IP definitivo confirmado, um exemplo de regra restrita à sub-rede é:

```powershell
New-NetFirewallRule -Name "Trajetto-HTTPS-LAN" -DisplayName "Trajetto HTTPS - rede local" -Direction Inbound -Action Allow -Protocol TCP -LocalAddress 172.16.2.214 -LocalPort 443 -RemoteAddress LocalSubnet -Profile Domain,Private -InterfaceAlias "Wi-Fi"
```

O TI deve adequar a regra à política da rede e, se necessário, restringir ao IP do PC de teste. Se o IP ou a interface mudar, atualize a regra e o comando de execução. Nenhuma regra foi criada automaticamente nesta sessão.

## Verificação no outro PC

1. Confirmar que o nome DNS resolve para o endereço privado definido pelo TI.
2. Abrir o endereço HTTPS confirmado, sem avisos de certificado.
3. Entrar com uma conta Google autorizada e conferir o retorno ao painel.
4. Testar consulta, filtros e PDF conforme as permissões dessa conta.

Se o navegador indicar um erro de certificado, o TI precisa corrigir a cadeia, o nome ou a confiança da emissora antes de continuar. Backups e proteção da pasta `data` continuam sendo necessários.

Referências: [regras de callback do Google](https://developers.google.com/identity/protocols/oauth2/web-server#uri-validation), [Flask com servidor ASGI](https://flask.palletsprojects.com/en/stable/deploying/asgi/), [suporte WSGI no Hypercorn](https://hypercorn.readthedocs.io/en/latest/how_to_guides/wsgi_apps.html).
