# Fase 2 · Etapa 11 — Revisão da fase

## 1. Objetivo

Ligar as dez etapas do RAG em uma visão só, corrigir o que apareceu na revisão e treinar a explicação.

**O que você vai aprender:** a seguir um documento do envio até a citação, a descobrir em que ponto uma resposta ruim nasceu e
a separar o que foi medido do que ainda é suposição.

---

## 2. Conceitos

### 2.1 O que existe agora

```
ENVIO (uma vez por documento)
arquivo ─► fila ─► texto ─► trechos de 800 ─► vetores ─► Postgres
 (01)      (05)   (02, 10)      (03, 07)        (04)         │
                                                             │
PERGUNTA (toda vez)                                          ▼
pergunta ─► busca por significado + palavras ─► 10 trechos ─► modelo ─► conferir [[1]] ─► tela
                      (06, 07)                                  (08)          (08)        (09)
```

São dois caminhos. O de cima é lento e acontece uma vez. O de baixo precisa ser rápido.

### 2.2 As ideias que se repetem

1. **Medir antes de escolher.** Modelo de embeddings, fórmula da busca, tamanho dos trechos e OCR foram decididos com testes.
   A receita pronta perdeu mais de uma vez.
2. **Um erro no começo contamina o resto.** Nenhum prompt conserta um texto mal extraído.
3. **Arquivo é entrada hostil.** Ele é lido em outro processo, com limite de tempo e memória.
4. **Guardar a origem desde o início.** Sem a página na extração, não há citação no fim.
5. **Dizer o que não se sabe.** Página ilegível, trecho não encontrado e citação inventada viram avisos, não silêncio.

### 2.3 A resposta saiu errada. E agora?

Procure **na ordem do caminho** e pare no primeiro erro:

| Pergunta | Onde olhar | Se falhou, o problema é |
|---|---|---|
| O texto está certo? | **Ver texto**, na aba Documentos | extração ou OCR |
| O trecho faz sentido sozinho? | rota `/chunks` | divisão |
| O trecho certo foi encontrado? | rota de busca do agente | busca |
| O trecho foi citado? | fontes, no chat | modelo ou regras |
| A resposta diz o que o trecho diz? | você, por enquanto | modelo (Fase 4) |

É comum culpar o modelo por um erro que nasceu na primeira linha.

---

## 3. Passo a passo

### 3.1 O caminho de um documento

Tente explicar cada passo **antes** de abrir a etapa indicada.

1. Você envia um PDF. A API confere tamanho, extensão e conteúdo e responde na hora. *(01, 09)*
2. Um worker reserva o documento por 1 minuto e vai renovando. *(05)*
3. Outro processo extrai o texto. Página sem texto vai para o OCR. *(02, 10)*
4. O texto é cortado em até 800 caracteres, sem quebrar frases quando possível. *(03, 07)*
5. Cada trecho vira 1.024 números. *(04)*
6. Você pergunta. A busca soma significado e palavras, só nos documentos daquele agente. *(06)*
7. Dez trechos numerados vão para o modelo com a pergunta. *(08)*
8. O servidor apaga citações inventadas e guarda as verdadeiras. *(08)*
9. Você clica no número e lê o trecho. *(09)*

### 3.2 Os defeitos da revisão

**Uma imagem de 1×4.000 pontos consumia toda a memória.** O motor de OCR amplia o lado menor até 736 pontos. O maior cresce
junto: seriam 2 bilhões de pontos. O limite de tamanho não ajudava, porque a imagem **original** é minúscula. Agora ela é
colada em uma folha branca mais larga:

```python
shortest = math.ceil(max(image.size) / MAX_PROPORTION)
```

No contêiner, o limite de memória teria encerrado só a leitura. Mas o documento inteiro falharia por causa de uma página.

**Um PDF com 2.000 páginas curtas era aberto 2.000 vezes.** A cada página com pouco texto, o arquivo era aberto de novo para
procurar uma foto. Em um arquivo simples já eram 11 segundos, e o limite é 30. Aberto uma vez só, caiu para cerca de 1 segundo.

Os dois tinham passado em todos os testes da etapa anterior. Apareceram ao perguntar: *qual é a pior entrada que ainda é
aceita?*

### 3.3 A suspeita errada

Às vezes o OCR repete um pedacinho ("2 pm" vira "2 t 2 pm"), porque as caixas de duas palavras se sobrepõem. Diminuir a caixa
resolveu o exemplo. Em dez páginas de texto comum, não melhorou nada: 2,10% de letras erradas antes, 2,12% depois. **Não
mudamos.** Um ajuste que conserta um exemplo pode ser só coincidência.

### 3.4 O teste que faltava: a busca funciona com OCR?

Desenhamos os 41 documentos da Etapa 07 como 141 páginas "escaneadas": tortas até 2 graus, borradas e com ruído. Depois,
fizemos as mesmas 48 perguntas.

| | Certo em 1º | Entre os 5 | Dentro de 8.000 caracteres |
|---|---|---|---|
| Texto digital | 46% | 85% | 92% |
| Lido por OCR | 54% | 81% | 90% |

- As diferenças cabem na margem de erro. O OCR **não** é melhor: os 54% são acaso.
- 2,4% das letras saíram erradas, em boa parte símbolos de tabelas e desenhos. Dos 1.825 números, 99,5% saíram certos.
- **Não compare com a tabela da Etapa 07.** Aqui os títulos não foram aproveitados, e o gabarito aceita pequenas diferenças de
  letras.

A lição: a busca tolera letras trocadas, porque olha o significado e várias palavras. A **resposta** não tolera um número
trocado. Por isso o aviso na tela continua importante.

---

## 4. Como testar

**O sistema:**

```bash
make up              # tudo saudável
make check           # 599 testes no backend, 170 no frontend
make measure-search  # a nota da busca
```

**De verdade.** Cadastre sua chave em **Configurações**, envie um documento seu e faça estas perguntas:

1. Uma com resposta direta. A fonte está certa?
2. Uma com outras palavras, sem repetir as do documento.
3. Uma que o documento **não** responde. O agente admite?
4. Uma continuação: "e quanto custa?"

**Você.** Marque o que consegue explicar em um minuto, sem consultar:

- [ ] A diferença entre o modelo de embeddings e o que conversa.
- [ ] Por que cortar o documento, e por que 800 caracteres.
- [ ] O que a busca por palavras acha e a por significado não.
- [ ] Por que a fila não perde um documento se o worker morrer.
- [ ] O que a conferência de citações garante e o que não garante.
- [ ] Por que um documento pode atacar o agente.
- [ ] Quando o OCR entra e por que não em tudo.

---

## 5. Erros comuns / armadilhas

Os tropeços **reais** desta fase:

| O que aconteceu | Lição | Etapa |
|---|---|---|
| Uma biblioteca enviava dados de uso sem avisar | "local" não significa "privado": confira | 04 |
| A fórmula mais recomendada piorou a busca | receita é ponto de partida, não resposta | 06 |
| Um terço dos erros era do gabarito | leia os erros antes de mexer no sistema | 07 |
| Testes passavam no Mac e falhavam no contêiner | teste onde o sistema roda | 10 |
| Uma imagem minúscula esgotou a memória | limite o que o arquivo **vira**, não só o que ele é | 11 |

**O que ainda falta:**

- **Conversar com um modelo real.** As respostas com citações só foram testadas com um modelo falso.
- Avisar, na citação do chat, que o trecho veio de uma imagem.
- Medir se a resposta é fiel ao trecho (Fase 4).
- Reduzir mais o risco de injeção de prompt (Fase 5).
- Limitar envios e dividir a fila entre as pessoas, antes de abrir ao público.
- Importar páginas da web (Fase 3, com a proteção contra SSRF).

---

## 6. Perguntas de entrevista

1. **Me conte sobre um projeto seu.** O roteiro de um minuto, atualizado:
   *"O Agent Studio é uma plataforma para criar agentes de IA sem código. Você envia documentos, e o agente responde com base
   neles e mostra a fonte. Fiz o RAG sem framework: extração, OCR, divisão em trechos, embeddings locais e busca híbrida no
   Postgres. Escolhi cada peça medindo com perguntas de resposta conhecida. O próximo passo são ferramentas, para o agente
   consultar APIs."*
2. **Um usuário diz que o agente respondeu errado. O que você faz?**
   Sigo o caminho: texto extraído, trechos, busca, resposta. Paro no primeiro ponto errado. Trocar o modelo é a última opção.
3. **RAG ou *fine-tuning*?**
   RAG para fatos que mudam e precisam de fonte. *Fine-tuning* para ensinar um jeito de responder. Dá para usar os dois.
4. **Por que não mandar o documento inteiro para o modelo?**
   Para um documento curto, pode ser melhor. Com muitos, o custo cresce a cada pergunta, e pode não caber. A busca também
   permite mostrar de onde veio cada fato.
5. **Por que Postgres, e não um banco vetorial dedicado?**
   Poucos milhares de trechos por agente cabem na busca exata. Um banco só dá transações, filtros por dono e menos peças para
   manter. Com volume muito maior, eu mediria de novo.

---

## 7. Para ir além

**O que vem na Fase 3:** ferramentas (*tool use*). Hoje o agente só lê. Ele vai poder **consultar** APIs, com um token que você
cadastra.

**Para se preparar:**
- Leia sobre *function calling*: o modelo não executa nada, só **pede** para executar.
- Pense em uma API que um agente seu precisaria consultar.

**Desafio:** desenhe de memória os dois caminhos da seção 2.1. Depois escolha uma seta e responda: o que acontece se ela falhar?
