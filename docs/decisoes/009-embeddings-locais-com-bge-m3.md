# ADR 009 — Embeddings locais com BGE-M3

- **Status:** aceita
- **Data:** 2026-12-23
- **Fase:** 2

## Contexto

A busca por significado precisa de um modelo que transforme texto em vetor. A Anthropic não oferece um. Usar o da
OpenAI ou do Google obrigaria todo usuário a ter chave deles, e enviaria os documentos inteiros a mais uma empresa.

## Opções consideradas

48 perguntas em português, com 48 textos (`backend/evals/search_pt.json`), em um Mac com 10 núcleos:

| | multilingual-e5-small | BGE-M3 | **BGE-M3 compactado** |
|---|---|---|---|
| Certo em 1º lugar | 25% | 73% | 69% |
| Certo entre os 5 primeiros | 60% | 94% | **92%** |
| Tamanho | 0,5 GB | 2,3 GB | **0,6 GB** |
| Tempo por trecho grande | 38 ms | 273 ms | 192 ms |
| Números por vetor | 384 | 1.024 | 1.024 |
| Licença | MIT | MIT | MIT |

Gerando um vetor por vez, como o sistema faz, o compactado chega a 71% e 94%.

**EmbeddingGemma:** não foi testado. A página oficial exige aceitar os termos do Google, e isso cabe ao dono do
projeto. Uma cópia sem essa barreira existe, mas usá-la seria contornar os termos.

## Decisão

- BGE-M3 com números de 8 bits, rodando no próprio backend com ONNX Runtime.
- Arquivos fixados por versão e conferidos por SHA-256 (`backend/scripts/download_model.py`), dentro da imagem.
- Vetores de 1.024 números no Postgres, com os títulos somados ao texto do trecho.
- Telemetria do ONNX Runtime desligada (`app/core/onnx.py`).

## Consequências

- ➕ Sem chave, sem cobrança por uso, e a geração dos vetores não envia o documento a ninguém.
- ➕ Funciona igual para quem usa Claude, ChatGPT ou Gemini.
- ➖ O backend usa cerca de 1,1 GB de memória depois do primeiro uso.
- ➖ A imagem cresce 0,6 GB, e o primeiro `make up` demora mais.
- ➖ Um documento muito grande leva minutos. Por isso o processamento vai para segundo plano na Etapa 05.
- ➖ Trocar de modelo exige migration e novos vetores para tudo.
- **Cuidado com os números:** o teste é pequeno e foi escrito por quem fez a comparação. Serve para escolher entre
  modelos, não para prometer 94% com documentos reais.
