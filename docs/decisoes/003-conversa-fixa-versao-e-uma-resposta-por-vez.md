# ADR 003 — Conversa com versão fixa e uma resposta por vez

- **Status:** aceita
- **Data:** 2026-12-23
- **Fase:** 1, impacta as Fases 3 (ferramentas), 4 (evals) e 6 (custo)

## Contexto

Uma conversa dura vários minutos, e cada resposta do modelo leva de um segundo a mais de um minuto.
Nesse tempo, alguém pode editar o agente ou enviar outra mensagem.

## Decisão 1: a conversa fixa a versão do agente

| | Sempre a versão atual | Versão fixada no início |
|---|---|---|
| Comportamento estável no atendimento | ❌ | ✅ |
| Saber o que gerou cada resposta | exige gravar por mensagem | ✅ |
| Correção urgente vale para conversas abertas | ✅ | ❌ |

Escolhemos fixar. O nome do agente não faz parte da versão e, se mudar, muda também nas conversas
abertas.

## Decisão 2: reserva com prazo

| | Trava de linha | Reserva com prazo (`answering_since`) |
|---|---|---|
| Garante uma resposta por vez | ✅ | ✅ |
| Conexão com o banco durante a resposta | presa | livre |
| Se o servidor cair | libera sozinha | libera após 15 minutos |

Escolhemos a reserva. Pergunta e resposta são salvas juntas, só depois que o modelo responde.

## Consequências

- ➕ O histórico é sempre formado por pares completos.
- ➕ Conversas lentas não esgotam o pool de conexões.
- ➖ Se a resposta falhar, a pergunta não fica salva: a tela precisa mantê-la para o reenvio.
- ➖ Uma resposta que falha no meio pode ter custado algo que não aparece no nosso registro.
- ➖ Corrigir um prompt com urgência não alcança as conversas já abertas.
