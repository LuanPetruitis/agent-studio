# Fase 3 · Etapa 01 — API de demonstração

## 1. Objetivo

Criar a API da **Pousada Maré Mansa**, fictícia, com quartos, disponibilidade e reservas. É ela que o agente vai chamar nas
próximas etapas.

**O que você vai aprender:** por que testar agentes contra um sistema que você controla e o que muda em uma API quando quem lê
as respostas é um modelo.

---

## 2. Conceitos

### 2.1 O que é uma ferramenta

Um modelo só escreve texto. Ele não sabe se há quarto livre no sábado. Uma **ferramenta** é uma função que ele pode **pedir**
para usarmos:

```
pessoa:   Tem quarto no sábado?
modelo:   quero usar check_availability(check_in=2027-01-09, check_out=2027-01-10)
sistema:  chama a API e devolve {"rooms": [{"name": "Chalé Família", ...}]}
modelo:   Tem sim! O Chalé Família está livre, por R$ 560.
```

O modelo escolhe. O nosso código executa. Nesta etapa construímos só o lado direito: a API.

### 2.2 Por que uma API nossa

| Testar contra | Problema |
|---|---|
| Uma API real | Custa, muda sem avisar, e um erro do agente faz uma reserva de verdade |
| Respostas fixas no teste | Rápido, mas não prova que a chamada HTTP funciona |
| **Uma API pequena e nossa** | Um serviço a mais para manter |

Ficamos com a terceira. As respostas fixas continuam úteis nos testes unitários.

### 2.3 O gabarito precisa ser previsível

Se as reservas fossem sorteadas, ninguém saberia dizer se o agente respondeu certo. Por isso há uma regra fixa:

| Quarto | Pessoas | Noite | Ocupado sempre |
|---|---|---|---|
| Suíte Mar | 2 | R$ 420 | sexta e sábado |
| Quarto Jardim | 3 | R$ 280 | sábado |
| Chalé Família | 5 | R$ 560 | nunca |

Para qualquer sábado, a resposta certa é "só o Chalé". Vamos usar isso nos testes de qualidade da Fase 4.

### 2.4 Uma API lida por um modelo

Uma pessoa lê a documentação uma vez. O modelo só tem o que recebe na hora. Isso muda alguns cuidados:

- **Nomes que se explicam.** `total_brl` diz que é o total e que está em reais. `price` deixaria o modelo adivinhar.
- **Descrição que diz também o que a operação não faz.** A lista de quartos avisa: "Não diz se estão livres".
- **Erros que ensinam a corrigir.** "Não existe o quarto 'cobertura'. Os quartos são: ..." permite tentar de novo.
- **Contas prontas.** O total vem calculado, porque modelos podem errar contas.

---

## 3. Passo a passo

### 3.1 A pousada (`demo-apis/app/inn.py`)

As regras ficam separadas do HTTP. A mais importante é saber se duas estadias se chocam:

```python
booking.stay.check_in < stay.check_out and stay.check_in < booking.stay.check_out
```

Leia assim: cada uma começa antes de a outra terminar. Com `<` em vez de `<=`, uma pessoa pode chegar no dia em que a outra sai.

A noite da saída não conta. De segunda a sexta são quatro noites, e a de sexta não é uma delas.

### 3.2 As rotas (`demo-apis/app/main.py`)

| Rota | O que faz |
|---|---|
| `GET /rooms` | Lista os quartos |
| `GET /availability` | Quartos livres e preço total |
| `POST /bookings` | Faz uma reserva (o agente só vai usar na etapa 08) |
| `GET /bookings/{code}` | Consulta uma reserva |

**O token.** Todas exigem `Authorization: Bearer <token>`. A comparação usa `secrets.compare_digest`, que leva o mesmo tempo para
qualquer erro. Um `==` para na primeira letra diferente, e esse tempo pode dar pistas a quem tenta adivinhar.

**Os códigos de erro.** Cada tipo de problema tem o seu, para o executor da etapa 03 saber o que houve:

| Código | Significa |
|---|---|
| 401 | token ausente ou inválido |
| 404 | não existe |
| 409 | existe, mas já está reservado |
| 422 | os dados não fazem sentido |

**O nome das operações.** O FastAPI criaria `list_rooms_rooms_get`. `name_operation` deixa só `list_rooms`. Na etapa 09, esse nome
vira o nome da ferramenta.

### 3.3 Duas reservas ao mesmo tempo

"Está livre?" e "reserve" são dois passos. Se outra pessoa entrar entre eles, o quarto é vendido duas vezes.

Aqui isso não acontece porque as rotas são `async` e não esperam por nada no meio. O Python só troca de tarefa em um `await`, então
cada reserva termina antes de a próxima começar. **Isso só vale com um processo e dados na memória.** Com um banco, seria preciso
uma transação ou uma restrição, como fizemos nas Fases 1 e 2.

### 3.4 Que dia é hoje?

O contêiner usa UTC. Às 22h no Brasil, lá já é amanhã, e uma entrada para hoje seria recusada. `get_today` pergunta a data no fuso
de São Paulo.

### 3.5 Docker, Makefile e CI

- **`demo-apis`** é um projeto separado, com as próprias dependências. O backend não importa nada dele: só conversa por HTTP, como
  faria com qualquer API.
- **Endereços:** no seu computador é `localhost:8200`. Dentro do Docker é `demo-apis:8000`.
- **`make check`** e o CI agora também testam essa API.

---

## 4. Como testar

```bash
make up
```

Abra <http://localhost:8200/docs>, clique em **Authorize** e digite `demo-token`. Ou pelo terminal, trocando as datas por um sábado
e um domingo futuros:

```bash
curl -H "Authorization: Bearer demo-token" "http://localhost:8200/availability?check_in=2027-01-09&check_out=2027-01-10&guests=2"
```

Deve aparecer só o Chalé Família. Experimente também sem o token, com uma data no passado e com seis pessoas.

```bash
make check-demo   # 55 testes
```

Para voltar ao estado inicial, reinicie o serviço. As reservas ficam só na memória:

```bash
docker compose restart demo-apis
```

---

## 5. Erros comuns / armadilhas

- **Contar o dia da saída como noite.** Cobra uma diária a mais e bloqueia o quarto à toa.
- **Usar `localhost` dentro do Docker.** Lá, `localhost` é o próprio contêiner.
- **Testar com a data de hoje.** O teste passa agora e falha no mês que vem. Nos testes, "hoje" é sempre 4 de janeiro de 2027.
- **Testar o agente em um sistema real.** Um erro de interpretação vira uma ação de verdade.

**Um defeito que os testes não pegavam:** trocamos o fuso por UTC de propósito, e tudo continuou passando. Só apareceria à noite.
Agora há um teste que simula 22h no Brasil.

**Limites conhecidos:**

- `demo-token` está público no repositório. Tudo bem, porque só protege dados inventados e a porta só abre no seu computador.
- Repetir o mesmo `POST` depois de uma falha de rede pode deixar dúvida se a reserva foi feita. Voltamos a isso na etapa 08.
- Datas inválidas ("ontem") geram uma mensagem em inglês, padrão do FastAPI. O modelo entende.

---

## 6. Perguntas de entrevista

1. **O modelo executa a ferramenta?**
   Não. Ele devolve um pedido, com o nome e os parâmetros. O nosso código valida, executa e devolve o resultado.
2. **Como você testa um agente que chama APIs?**
   Contra uma API que controlo, com respostas previsíveis. Assim sei a resposta certa e nenhum erro alcança um sistema real.
3. **O que muda no desenho de uma API quando o cliente é um LLM?**
   Nomes, descrições e erros viram parte do prompt. Campos com unidade, descrições claras e erros que dizem como corrigir reduzem
   as tentativas erradas.
4. **Como evitar que duas pessoas reservem o mesmo quarto?**
   Conferir e gravar precisa ser um passo só. Em um banco, com transação e uma restrição que impeça estadias sobrepostas.
5. **Por que comparar segredos com `compare_digest`?**
   Porque uma comparação comum termina mais cedo quando erra no começo, e o tempo pode revelar o segredo aos poucos.

---

## 7. Para ir além

- Abra <http://localhost:8200/openapi.json>. Na etapa 09, esse arquivo vai virar ferramentas sozinho.
- **Desafio:** leia só os nomes e as descrições das quatro rotas. Alguma pergunta de um hóspede ficaria sem uma rota clara?
- **Próxima etapa:** cadastrar ferramentas em um agente, com o token guardado no cofre.
