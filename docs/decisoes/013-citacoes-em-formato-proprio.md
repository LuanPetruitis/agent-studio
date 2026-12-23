# ADR 013 — Citações em formato próprio, conferidas pelo servidor

- **Status:** aceita
- **Data:** 2026-12-23
- **Fase:** 2

## Contexto

O agente precisa dizer de onde tirou cada informação, com Claude, ChatGPT ou Gemini.

## Opções consideradas

| | Citações do provedor | Resposta em JSON | **Marcas no texto: `[[1]]`** |
|---|---|---|---|
| Igual nos três provedores | ❌ cada um tem a sua | quase | ✅ |
| Texto aparece enquanto é escrito | ✅ | difícil: JSON pela metade | ✅ |
| Garante que o trecho existe | ✅ | conferindo | conferindo |

## Decisão

- Dez trechos numerados vão junto com a **pergunta**, não no prompt do sistema.
- O modelo escreve `[[1]]` ou `[[1, 2]]` depois de cada fato. Colchetes duplos são raros em texto comum, e o que está
  dentro de código é ignorado.
- O servidor apaga números que não existem e guarda, com a resposta, uma **cópia** dos trechos citados.
- A busca usa a pergunta e, em separado, a pergunta anterior com a atual. Cada uma fornece metade dos trechos.
- As marcas e os trechos antigos não voltam no histórico: na pergunta seguinte, o número 1 é outro trecho.

## Consequências

- ➕ Trocar de provedor não muda nada na tela nem no banco.
- ➖ A conferência prova que o trecho **existe**, não que ele **diz** o que a resposta afirma. Medir isso é assunto da Fase 4.
- ➖ Apagar um documento não apaga os trechos já citados em conversas antigas.
- ➖ Cada pergunta leva até 8.000 caracteres a mais, cerca de 2 a 3 mil tokens. No Opus 5.6, perto de US$ 0,01.
- ➖ Instruções no prompt reduzem, mas não eliminam, o risco de um documento malicioso (injeção de prompt).
