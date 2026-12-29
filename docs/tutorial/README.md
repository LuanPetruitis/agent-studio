# Tutorial — Agent Studio

Capítulos de estudo gerados a cada etapa do projeto. Siga na ordem.

| Fase | Etapa | Capítulo | Tema |
|---|---|---|---|
| 0 | 01 | [Estrutura do monorepo](fase-00-etapa-01-estrutura-monorepo.md) | Monorepo, 12-factor, `.env`, `.gitignore` |
| 0 | 02 | [Postgres + pgvector no Docker](fase-00-etapa-02-postgres-pgvector-docker.md) | Docker Compose, volumes, healthcheck, embeddings, distância de cosseno |
| 0 | 03 | [Backend FastAPI](fase-00-etapa-03-backend-fastapi.md) | uv, ASGI, async, Pydantic, configuração tipada |
| 0 | 04 | [Backend conectado ao banco](fase-00-etapa-04-sqlalchemy-alembic.md) | SQLAlchemy assíncrono, pool, migrations, readiness |
| 0 | 05 | [Testes e qualidade do backend](fase-00-etapa-05-testes-qualidade.md) | pytest, fixtures, mocks, ruff, mypy, teste de mutação |
| 0 | 06 | [Frontend Next.js](fase-00-etapa-06-frontend-nextjs.md) | Server × Client Components, CORS, shadcn/ui, testes de componente |
| 0 | 07 | [Tudo no Docker Compose](fase-00-etapa-07-docker-compose-completo.md) | Multi-stage, camadas, rede, ordem de partida, hot reload, Makefile |
| 0 | 08 | [CI no GitHub Actions](fase-00-etapa-08-ci-github-actions.md) | Integração contínua, services, smoke test, segurança do CI |
| 0 | 09 | [Revisão da fase](fase-00-etapa-09-revisao.md) | O caminho de uma requisição, autoavaliação, como contar o projeto |
| 1 | 01 | [Tabelas do agente](fase-01-etapa-01-tabelas-do-agente.md) | Prompt como código, versões imutáveis, chaves compostas e adiadas, revisão de migrations |
| 1 | 02 | [API de agentes](fase-01-etapa-02-api-de-agentes.md) | REST, camadas, validação, atualização perdida, travas, isolamento |
| 1 | 03 | [Primeira chamada ao Claude](fase-01-etapa-03-primeira-chamada-ao-claude.md) | Messages API, system prompt, tokens, `stop_reason`, erros, LLM falso nos testes |
| 1 | 04 | [Conversas com memória](fase-01-etapa-04-conversas-com-memoria.md) | Histórico, janela de contexto, custo por mensagem, concorrência |
| 1 | 05 | [Streaming no backend](fase-01-etapa-05-streaming-no-backend.md) | SSE, tempo até o primeiro texto, erros no meio da resposta, cancelamento |
| 1 | 06 | [Telas de agentes](fase-01-etapa-06-telas-de-agentes.md) | Formulários, erros por campo, conflito de edição, acessibilidade, `cacheComponents` |
| 1 | 07 | [Playground](fase-01-etapa-07-playground.md) | Ler streaming com `fetch`, parar e recuperar respostas, custo na tela, telas escondidas |
| 1 | 08 | [Versões na interface](fase-01-etapa-08-versoes-na-interface.md) | Histórico, diff palavra por palavra, restaurar como `git revert`, teste por propriedade |
| 1 | 09 | [Layout moderno](fase-01-etapa-09-layout-moderno.md) | Tokens de design, tema sem piscar, Markdown de um modelo com segurança |
| 1 | 10 | [Página de conversas](fase-01-etapa-10-pagina-de-conversas.md) | Listar sem baixar tudo, consulta com agregação, continuar conversas, isolamento |
| 1 | 11 | [Revisão da fase](fase-01-etapa-11-revisao.md) | O caminho de uma mensagem, defeitos entre as partes, autoavaliação, como contar o projeto |
| 1.5 | 01 | [Contas e sessões](fase-01.5-etapa-01-contas-e-sessoes.md) | Hash de senha, sessão em cookie, CSRF, ataque de tempo |
| 1.5 | 02 | [Isolamento por usuário](fase-01.5-etapa-02-isolamento.md) | Autorização, IDOR, multi-tenant, teste que cobre rotas futuras |
| 1.5 | 03 | [Telas de login](fase-01.5-etapa-03-telas-de-login.md) | Porta do app, sessão que termina no meio do uso, sair de verdade |
| 1.5 | 04 | [O cofre de chaves](fase-01.5-etapa-04-cofre.md) | Hash × criptografia, AES-GCM, dados associados, troca da chave-mestra |
| 1.5 | 05 | [Configurações: as chaves de cada um](fase-01.5-etapa-05-configuracoes.md) | Validar com serviço externo, erros que vazam segredos, `PUT` × `POST`, conexões do banco |
| 1.5 | 06 | [O adaptador da OpenAI](fase-01.5-etapa-06-adaptador-openai.md) | Padrão adapter, Messages × Responses API, cache de prompt e custo, erros no meio do streaming |
| 1.5 | 07 | [O adaptador do Gemini](fase-01.5-etapa-07-adaptador-gemini.md) | Interactions API, recusa × falha, tokens de raciocínio, documentação × resposta real |
| 1.5 | 08 | [Provedor e modelo em cada agente](fase-01.5-etapa-08-provedor-e-modelo.md) | BYOK, escolha em tempo de execução, tempo de vida de um segredo, teste de mutação |
| 1.5 | 09 | [Revisão da fase](fase-01.5-etapa-09-revisao.md) | O caminho de uma chave, esgotamento de conexões, dados em mensagens de erro, roteiro de entrevista |
| 2 | 01 | [Envio de documentos](fase-02-etapa-01-envio-de-documentos.md) | Upload seguro, limite de tamanho, assinatura de arquivo, hash de conteúdo |
| 2 | 02 | [Extração de texto](fase-02-etapa-02-extracao-de-texto.md) | PDF × DOCX, metadados para citação, bomba de compressão, processo × thread |
| 2 | 03 | [Divisão em trechos](fase-02-etapa-03-divisao-em-trechos.md) | Chunking recursivo, tamanho, sobreposição, chave estrangeira composta |
| 2 | 04 | [Embeddings](fase-02-etapa-04-embeddings.md) | Vetor de significado, escolha de modelo com medição, quantização, telemetria escondida |
| 2 | 05 | [Processamento em segundo plano](fase-02-etapa-05-segundo-plano.md) | Fila no Postgres, `SKIP LOCKED`, reserva com prazo, novas tentativas |
| 2 | 06 | [Busca híbrida](fase-02-etapa-06-busca-hibrida.md) | Busca por palavras em português, IDF, por que o RRF piorou, busca exata sem índice |
| 2 | 07 | [Medição da busca](fase-02-etapa-07-medicao-da-busca.md) | Conjunto de avaliação, recall e MRR, margem de erro, tamanho dos trechos |
| 2 | 08 | [Resposta com citações](fase-02-etapa-08-resposta-com-citacoes.md) | Montagem do contexto, conferência das citações, injeção de prompt |
| 2 | 09 | [Telas de documentos](fase-02-etapa-09-telas-de-documentos.md) | Envio de arquivos, polling, estados de um trabalho em segundo plano |
| 2 | 10 | [OCR](fase-02-etapa-10-ocr.md) | Ler imagens, escolher medindo, ordem de leitura, limites de memória |
| 2 | 11 | [Revisão da fase](fase-02-etapa-11-revisao.md) | Os dois caminhos do RAG, onde nasce uma resposta errada, busca com OCR, roteiro de entrevista |
| 3 | 01 | [API de demonstração](fase-03-etapa-01-api-de-demonstracao.md) | O que é uma ferramenta, uma API lida por um modelo, gabarito previsível, reservas simultâneas |
| 3 | 02 | [Cadastro de ferramentas](fase-03-etapa-02-cadastro-de-ferramentas.md) | JSON Schema, descrições para o modelo, token preso ao endereço |
| 3 | 03 | [O executor de chamadas](fase-03-etapa-03-executor-de-chamadas.md) | SSRF, DNS rebinding, validar o que o modelo escreve, limites de tempo e tamanho |
| 3 | 04 | [O ciclo do agente](fase-03-etapa-04-ciclo-do-agente.md) | Agente como laço, raciocínio criptografado, limite de rodadas, custo somado |
| 3 | 05 | [Ferramentas com ChatGPT e Gemini](fase-03-etapa-05-ferramentas-chatgpt-gemini.md) | Um laço para três provedores, remontar o streaming, JSON quebrado |
| 3 | 06 | [Telas de ferramentas](fase-03-etapa-06-telas-de-ferramentas.md) | Cadastrar API, descrever a ferramenta, testar a chamada, segredo só de ida |
