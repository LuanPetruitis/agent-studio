# ADR 014 — OCR local com RapidOCR

- **Status:** aceita
- **Data:** 2026-12-23
- **Fase:** 2

## Contexto

PDFs escaneados e fotos não têm letras, só pontos. Precisamos ler português, sem custo por página e sem enviar documentos
para fora.

## Opções medidas

Doze páginas criadas por nós, com texto conhecido: limpas, tortas, com ruído, em baixa resolução, com sombra, de lado,
com tabela e em colunas. A medição rodou em um contêiner Linux, com 4 processadores.

| | Tesseract 5.5 (`por`) | **RapidOCR 3.10 (PP-OCRv6)** |
|---|---|---|
| Página limpa, letras erradas | 0,2% | 0,2% |
| Foto torta e com sombra, letras erradas | **20,1%** | **0,3%** |
| Foto torta e com sombra, números certos | **82%** | **100%** |
| Página torta 6 graus, números certos | 91% | 100% |
| Tempo por página | 0,2 a 1,3 s | 0,7 a 1,5 s |
| Instalação | pacote do sistema | pacote Python, com os modelos dentro |
| Licença | Apache 2.0 | Apache 2.0 |

Os dois misturaram as duas colunas de um texto. O RapidOCR também devolveu fora de ordem as linhas de páginas viradas.

Não medimos serviços pagos nem modelos com visão (Claude, ChatGPT, Gemini): custam por página, exigem chave e enviam o
documento para fora.

## Decisão

- **RapidOCR**, no nosso computador, com o `onnxruntime` que já usávamos nos embeddings.
- Código próprio para o que faltava: descobrir para que lado a página está e montar a ordem de leitura.
- O OCR só lê páginas **sem texto**, ou com quase nenhum texto sobre uma foto. Texto digital é exato e nunca é trocado por
  uma leitura.
- Limites: 60 s por página, 200 páginas e 15 minutos por arquivo. O que sobra é contado e avisado na tela.
- **pypdfium2** desenha as páginas do PDF.

Com esse código, cada página leva de 1 a 3 segundos, e 26 páginas de teste ficaram com até 1,2% de letras erradas, em geral por causa de espaços.

Na busca, 41 documentos "escaneados" tiveram resultado parecido com o do texto digital: 90% e 92% dos trechos certos
dentro de 8.000 caracteres ([Etapa 11](../tutorial/fase-02-etapa-11-revisao.md)).

## Consequências

- ➕ Sem custo por página, e o documento não sai do computador.
- ➖ As páginas do teste são **sintéticas**. Documentos reais, amassados ou borrados, devem ter mais erros.
- ➖ Letra de mão não foi testada.
- ➖ Uma leitura pode trocar um número. A tela avisa, mas a citação no chat ainda não.
- ➖ Cerca de 170 MB a mais na imagem, e até 0,8 GB de memória durante a leitura.
- ➖ Um arquivo de 200 páginas pode ocupar o worker por vários minutos, e os outros esperam.
