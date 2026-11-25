# Respostas de acompanhamento com dados públicos

O relatório automático responde perguntas observáveis sobre a trajetória do egresso. As respostas se referem aos perfis efetivamente coletados e podem refletir informações desatualizadas. Não há garantia de precisão absoluta nem confirmação direta pelo egresso.

O bloco `respostas_acompanhamento` registra situação profissional, modalidade de atuação, natureza da organização, compatibilidade com a formação, declaração sobre contribuição para contratação, mudança profissional após a conclusão, declaração sobre relação dessa mudança com o curso, pós-graduação, continuidade acadêmica e registro em conselho. Nome, curso e ano de formação continuam como referências do cadastro; não são tratados como confirmação extraída dos perfis.

Satisfação, sucesso percebido, sugestões de melhoria, avaliação dos conteúdos, recomendação do curso, intenção de pós-graduação e interesse em atividades institucionais ficam fora da análise automática. Telefone e WhatsApp também não integram essa coleta.

## Evidências e respostas desconhecidas

Cada resposta identificada deve citar uma fonte coletada, um campo por JSON Pointer e o valor integral desse campo. O servidor verifica essas referências contra os dados originais e descarta citações inexistentes, alteradas ou provenientes de metadados internos. Endereços de fonte são derivados dos perfis informados; URLs fornecidas pelo modelo não são usadas. Essa verificação comprova a origem da citação, não a veracidade do perfil nem, por si só, sua interpretação semântica.

O modelo interpreta os campos. O servidor também aplica critérios conservadores de temporalidade, modalidade, natureza da organização, pós-graduação e registro. Quando faltam os requisitos, a resposta fica como **Não identificado**, nunca como uma negativa presumida. Divergências documentadas aparecem como **Informações divergentes**. Os critérios privilegiam evitar afirmações sem suporte e podem deixar sem resposta fatos verdadeiros descritos em formatos não reconhecidos.

Atuação atual no LinkedIn exige marcadores estruturados de vínculo em curso. Cargo recente sem marcador atual não basta. No Lattes, exige-se cargo ou vínculo e período explicitamente atual em atuação profissional. Uma pós-graduação em andamento não comprova emprego. A modalidade de emprego exige descrição explícita; a carga horária integral, sozinha, não comprova vínculo empregatício. Cargo de CEO não comprova propriedade.

A natureza jurídica não é inferida pelo nome de um hospital ou empresa. Em vínculos simultâneos, a natureza deve corresponder à organização selecionada no relatório.

Pós-graduação exige registro em formação acadêmica, instituição e períodos coerentes. Cursos livres, certificações, bancas e orientações não são titulação. Término futuro é previsão. Ano corrente sem data ou estado explícito suficiente não é considerado conclusão comprovada. A ausência de data final não demonstra andamento. Registro em conselho exige menção pessoal explícita de registro ou inscrição; não comprova regularidade atual.

Mudança de cargo, função ou setor exige situações comparáveis com títulos diferentes e datas suficientes. Mudança no mesmo ano da conclusão sem mês ou dia não estabelece que foi posterior. Outra empresa com o mesmo cargo não comprova mudança de função. A contribuição do curso para contratação ou mudança exige declaração explícita referente à formação de referência; sequência temporal e compatibilidade profissional não demonstram causalidade. Essas declarações podem ser raras nas fontes públicas.

## Relatório e compatibilidade

A tela e o PDF apresentam um relatório descritivo, sem perguntas ou cartões de respostas. As informações verificadas são integradas às seções de inserção e trajetória profissional, comparação com a formação, continuidade acadêmica e registro profissional. Os textos incluem cargos, organizações, períodos, modalidade de atuação, estudos e declarações documentadas, conforme a disponibilidade das fontes. As perguntas permanecem apenas na estrutura interna de validação. Fontes, citações e limitações ficam reunidas no apêndice.

A síntese final é construída a partir dos resultados consolidados para evitar contradições com a situação profissional e acadêmica identificada. A consulta recebe uma data própria, distinta da data de atualização do perfil. No salvamento, na leitura do detalhe e na exportação individual, as referências são conferidas novamente usando os dados coletados preservados no registro.

A comparação também aproveita as descrições das experiências anteriores, sem confundi-las com a atuação atual. Para graduações explicitamente de computação, títulos e atividades específicos de informática, sistemas ou software permitem recuperar a compatibilidade de campo quando o agente se abstém. Essa recuperação exige registro profissional verificável; habilidades isoladas, cargo genérico e outro vínculo simultâneo não classificam o cargo selecionado. Ela não comprova contribuição causal da graduação. Funções paralelas sem descrição suficiente ficam explicitadas como lacuna.

O ano do cadastro é uma referência, sem afirmar conclusão comprovada. Divergências com o término da mesma graduação no LinkedIn aparecem na síntese e nas limitações. A jornada `Full-time` é apresentada como dedicação em tempo integral, sem presumir CLT ou outra modalidade jurídica. A seleção automática de evidências prioriza cargos, organizações, datas e descrições; exclui logos, IDs e estatísticas. Certificações com o título simples e com o mesmo emissor são consolidadas. Limitações genéricas do modelo são substituídas por lacunas conferidas, preservando avisos operacionais de coleta e pesquisa.

Registros anteriores continuam legíveis e recebem aviso para atualizar a análise. A base existente não é reprocessada nem alterada automaticamente. Uma nova consulta aos provedores pode retornar informações diferentes; a aplicação não inventa respostas faltantes durante a leitura de registros antigos.

O contrato do webhook mantém `nome_aplicacao`, `prompt` e `provider`. O schema enviado no prompt exige o bloco de respostas. Para compatibilidade, a ausência desse bloco ou uma pergunta com formato inválido resulta em resposta não identificada, com limitação registrada, sem impedir a análise dos demais campos válidos. As referências continuam sujeitas à conferência contra as fontes coletadas. Valores `null` em campos textuais e listas são tratados como ausência explícita; os campos principais continuam obrigatórios e tipos arbitrários não são convertidos. Falhas no contrato principal identificam o campo e a regra nos logs e na mensagem da análise, sem expor valores do perfil. Nenhum novo provedor ou dependência foi adicionado.

## Verificação

Os campos `situacao_continuidade_academica` e `evidencias_relacao_formacao` podem estar ausentes na resposta de webhooks anteriores. Como o servidor os recalcula a partir das respostas com evidências conferidas, sua ausência é inicializada com `Não identificada` e lista vazia, respectivamente, e não interrompe a análise. Esses padrões não comprovam ausência de estudos nem de relação com a formação.

Se a resposta omitir outros campos obrigatórios na raiz, o servidor solicita uma única nova geração ao webhook, enviando o prompt original e a lista dos campos ausentes. A nova resposta precisa passar pela validação completa; o servidor não preenche esses campos nem combina as duas respostas. Isso pode acrescentar uma chamada ao agente e aumentar o tempo da análise. Erros de transporte, JSON inválido, tipos incorretos e campos extras não acionam essa tentativa. Se o segundo resultado também for inválido, a análise informa a falha normalmente.

O prompt também pede que o agente consulte o Google antes de responder às perguntas verificáveis publicamente. A busca precisa estar habilitada no workflow. O webhook devolve as consultas realizadas e as fontes encontradas no envelope `pesquisa_google`. O Trajetto registra a cobertura da busca e valida os trechos citados. Veja o [contrato do workflow](AGENTE_PESQUISA_GOOGLE.md).

Os testes cobrem referências falsas, trechos alterados e negações, situação atual, desemprego, modalidades, natureza da organização, datas de mudança, pós-graduação, certificações, conselhos, divergências, salvamento e PDF. Esses testes verificam as regras implementadas e não medem precisão estatística do modelo ou qualidade dos dados dos provedores. Uma avaliação de precisão exige amostra revisada por pessoas e comparação dos resultados com as fontes e com os egressos.
