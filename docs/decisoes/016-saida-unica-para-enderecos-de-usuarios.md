# ADR 016 — Uma saída única para os endereços que os usuários escolhem

- **Status:** aceita
- **Data:** 2026-12-29
- **Fase:** 3

## Contexto

O usuário cadastra o endereço de uma API, mas quem conecta é o nosso servidor. Ele enxerga o banco e outros serviços internos.
Usar um servidor para alcançar o que a pessoa não alcança é o ataque **SSRF**.

## Opções consideradas

| | Conferir o endereço e depois chamar | Um proxy de saída separado | **Conferir dentro da conexão** |
|---|---|---|---|
| O DNS muda entre conferir e conectar | ❌ passa | ✅ barrado | ✅ barrado |
| Mais um serviço para manter | não | sim | não |
| Protege se outra parte do código errar | não | sim | só quem usa esta saída |

## Decisão

- `app/core/outbound.py` é a **única** saída para endereços escolhidos por usuários. Ela pergunta ao DNS uma vez, confere **todos** os
  números recebidos e conecta no mesmo número que conferiu.
- Só passam endereços que são com certeza da internet. A exceção é a API de demonstração, com servidor e porta exatos, e só em
  desenvolvimento.
- Usamos `httpcore2`, a camada de baixo do cliente HTTP. Ela não segue redirecionamentos, não guarda cookies, não lê proxies do
  ambiente e não descompacta. Cada um desses recursos seria um risco aqui.
- Cada chamada abre a própria conexão, e por isso passa de novo pela conferência.
- Limites: 15 segundos no total e 20 mil caracteres de resposta.

## Consequências

- ➕ A importação de páginas da web (etapa 10) usa a mesma saída.
- ➖ Abrir uma conexão por chamada custa alguns milissegundos.
- ➖ APIs que respondem com redirecionamento não funcionam: é preciso cadastrar o endereço final.
- ➖ Em produção, vale somar uma regra de rede no servidor. Duas barreiras diferentes não falham pelo mesmo motivo.
