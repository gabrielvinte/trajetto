# Pesquisa Google no webhook do agente

O Trajetto envia os campos `nome_aplicacao`, `prompt` e `provider` ao webhook existente. O workflow continua responsável pela autenticação, pelos passos de pesquisa e pela resposta. O prompt já orienta a verificar cada pergunta objetiva antes de escrever a análise. Para executar essa etapa, o workflow precisa de uma ferramenta de pesquisa Google configurada.

1. Antes do nó que produz a análise estruturada, planeje pesquisas para as chaves de `respostas_acompanhamento`. Pesquise o que pode ser verificado publicamente. Use termos mínimos e fontes institucionais, como o site do empregador, a universidade e o conselho profissional. Evite enviar e-mail, telefone, documentos e o JSON integral do perfil à ferramenta de busca.
2. Execute as consultas com a ferramenta Google configurada no workflow. Marque uma chave em `consultadas` somente se a ferramenta executou a busca. Marque a chave mesmo que a busca tenha retornado zero resultados úteis. Perguntas sem consulta ficam fora da lista.
3. Reúna até 24 resultados relevantes com a chave da pergunta, o título publicado, a URL HTTPS da página original e o trecho publicado. Para natureza jurídica, o título ou o trecho deve identificar a organização do cargo atual, e o trecho precisa sustentar a classificação. Compare os resultados com os perfis e descarte homônimos. Uma URL da página de resultados do Google não serve como referência.
4. Entregue o objeto ao nó de análise como dados em `Google`. A lista `resultados` precisa manter a mesma ordem na resposta final. O agente pode citar a posição por `/resultados/N/trecho`. Monte `pesquisa_google` a partir da saída da ferramenta e do registro de execução do workflow, independentemente do texto produzido pelo modelo.
5. Preserve `resposta` no envelope existente. Adicione `pesquisa_google` ao lado dela usando o formato abaixo. Se a ferramenta falhar antes de executar qualquer busca, envie apenas `resposta`. O Trajetto sinaliza que a pesquisa não foi confirmada.

Exemplo de metadados de uma consulta. Em execução real, `resposta` contém o objeto completo do schema enviado no prompt.

```json
{
  "resposta": {},
  "pesquisa_google": {
    "provedor": "google",
    "consultadas": ["tipo_organizacao"],
    "resultados": [
      {
        "pergunta": "tipo_organizacao",
        "titulo": "Sobre o Grupo Exemplo",
        "url": "https://www.example.org/institucional",
        "trecho": "O Grupo Exemplo é uma companhia privada de capital aberto."
      }
    ]
  }
}
```

O Trajetto só aceita citações que correspondam ao trecho e à pergunta informados no envelope. A natureza da organização ainda exige correspondência com o vínculo atual. Nas perguntas sobre o egresso, a pesquisa complementa as evidências de atuação, formação ou declaração pessoal exigidas pelo relatório. Ausência na busca não é confirmação de desemprego, de ausência de estudos ou de regularidade profissional.

No n8n, a integração [SerpApi Official](https://n8n.io/integrations/serpapi/) é uma opção para manter o modelo de análise atual com uma etapa separada de pesquisa. A documentação oficial informa que o nó Google Search antigo foi descontinuado a partir da versão 2.35.0. [Documentação do n8n](https://docs.n8n.io/integrations/builtin/cluster-nodes/sub-nodes/n8n-nodes-langchain.toolserpapi/)
