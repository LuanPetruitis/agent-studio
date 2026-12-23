# Fase 1 · Etapa 08 — Versões na interface

## 1. Objetivo

Ver o histórico de um agente, comparar versões palavra por palavra e restaurar uma antiga.

**O que você vai aprender:** por que restaurar é avançar, como funciona um diff e como testar uma regra
para qualquer entrada.

---

## 2. Conceitos

### 2.1 Por que versões importam mais com LLMs

Em um programa comum, você lê a mudança e prevê o efeito. Com um prompt, não: trocar "três frases" por
"cinco frases" pode deixar as respostas melhores ou só mais caras. Por isso você precisa saber **o que
mudou** e poder **voltar**.

### 2.2 Restaurar é avançar

Há duas formas de voltar para a versão 1 quando a atual é a 3:

| | Apontar de novo para a 1 | Criar a 4 igual à 1 (nosso) |
|---|---|---|
| Histórico | 1, 2, 3, e a atual é a 1 | 1, 2, 3, 4 |
| Dá para saber que houve volta | não | sim |
| Próxima edição | tentaria criar outra 3 | cria a 5 |

É a diferença entre `git reset` e `git revert`. A ADR 002 previa a primeira forma e foi corrigida.

### 2.3 Como funciona um diff

Comparar dois textos é achar a **maior sequência de palavras em comum**, na mesma ordem. O que sobra no
antigo foi removido; o que sobra no novo foi adicionado.

```
antes:   Seja  formal  e breve.
depois:  Seja  alegre  e breve.
comum:   Seja          e breve.
```

O algoritmo clássico (LCS) preenche uma tabela com uma célula para cada par de palavras. Dois textos de
10 mil palavras dariam 100 milhões de células, então precisamos de limites.

---

## 3. Passo a passo

### 3.1 Backend: nada novo

Restaurar é um `PUT` com a configuração antiga e `base_version` igual à versão atual. Ele já cria a
versão e já recusa com 409 se alguém salvou antes. Só entrou um teste que garante esse uso.

### 3.2 `src/lib/diff.ts`: a comparação

1. **Pula o que é igual no começo e no fim.** A maioria das edições mexe em um trecho pequeno.
2. **Compara palavra por palavra.**
3. **Se a tabela passar de 4 milhões de células**, compara linha por linha.
4. **Se ainda passar**, mostra o texto inteiro como trocado.

### 3.3 `version-history.tsx`: o histórico

Ele só é baixado quando você clica em **Histórico**, porque cada versão traz o prompt inteiro.

Cada item resume o que aconteceu: "Mudou: Tom de voz", "Versão inicial" ou "Igual à versão 1". Nada disso
está no banco: a tela calcula comparando as configurações.

Em **Detalhes** há duas comparações, que respondem a perguntas diferentes:

- **O que mudou da versão 2 para a 3:** o que aquela edição fez.
- **O que muda no agente se você restaurar:** da configuração atual para a antiga.

### 3.4 Restaurar sem surpresas

| Situação | O que acontece |
|---|---|
| Há texto não salvo no formulário | pergunta antes de descartar |
| Alguém salvou antes | não restaura e mostra o histórico atualizado |
| A versão usa um modelo que saiu de linha | diz qual campo não é mais aceito |
| Ela é igual à atual | não oferece restaurar |

### 3.5 Não depender só da cor

Removido fica riscado e adicionado fica sublinhado, além do vermelho e do verde. Quem não distingue as
cores também entende. O leitor de tela ouve "Removido" e "Adicionado".

---

## 4. Como testar

```bash
make check
```
Esperado: **152 testes no backend** e **72 no frontend**.

Na tela: edite um agente duas vezes, abra o Histórico, veja os detalhes e restaure a versão 1.

**Um teste para qualquer texto.** Em vez de só exemplos, um teste gera 500 pares aleatórios e verifica
uma regra que sempre vale: sem as adições sobra o texto antigo, e sem as remoções sobra o novo. É a ideia
de *property-based testing*.

Quinze defeitos injetados: 13 pegos de primeira. Um mostrou um teste fraco, que foi reforçado. O outro
não mudava o comportamento.

---

## 5. Erros comuns / armadilhas

- **Apagar as versões mais novas ao voltar.** Conversas antigas apontam para elas.
- **Comparar por linha um prompt em parágrafos.** Uma palavra trocada marcaria o parágrafo inteiro.
- **Rodar o LCS sem limite.** A aba do navegador trava.
- **Inverter antes e depois.** O usuário acharia que restaurar faz o contrário.
- **O nome não volta.** Ele é a identidade do agente, não faz parte da versão.
- **A lista não tem páginas.** Com centenas de versões, será preciso carregar aos poucos.

---

## 6. Perguntas de entrevista

**1. Como você implementaria "restaurar versão"?**
Criando uma versão nova com o conteúdo da antiga. O histórico continua completo e em ordem, e o que
aponta para versões antigas segue válido.

**2. Por que versionar prompts?**
O efeito de uma mudança não é previsível. É preciso saber qual versão gerou cada resposta, comparar e
voltar.

**3. Como funciona um diff e quanto custa?**
Acha a maior subsequência comum. A versão com tabela custa O(n × m) em tempo e memória, então cortamos
o que é igual nas pontas e limitamos o tamanho.

**4. O que é property-based testing?**
Em vez de exemplos, você declara uma propriedade que vale para toda entrada e a testa com muitos casos
gerados.

---

## 7. Para ir além

- Leia sobre o algoritmo de Myers, usado pelo Git, que é rápido quando os textos são parecidos.
- Converse com o agente em duas versões e compare. Na Fase 4, isso vira uma medição automática.
- Pense em como mostrar **quem** criou cada versão, quando houver usuários (Fase 1.5).
