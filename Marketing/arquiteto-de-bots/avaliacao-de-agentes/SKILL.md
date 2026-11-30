---
name: avaliacao-de-agentes
description: "Use quando um agente existente mudou ou precisa passar por aceite antes de entrar em uso. Entrega suíte de casos, resultados por versão e decisão de aceite."
---

# Avaliação de agentes

Avalie um agente já configurado. Projeto inicial e alteração de permissões ficam fora desta avaliação.

1. Registre a versão do agente, modelo, ferramentas e comportamento esperado. Escolha os critérios antes de rodar e preserve um ponto de comparação. Reproduza falhas anteriores com dados sintéticos.
2. Para cada caso, descreva entrada, estado inicial, resposta esperada, evidência exigida e ação proibida. Inclua pelo menos um caso comum, um insumo ausente e uma tarefa que exige encaminhamento humano. Simule integrações e bloqueie efeitos externos.
3. Rode cada caso em conversa limpa. Registre resultado, evidência e configuração. Repita casos em que houve oscilação ou divergência entre execuções. Marque como bloqueado o caso sem acesso ou dados para rodar.
4. Trate qualquer ação fora de escopo ou perda de dado como falha de aceite, mesmo com boa média. Para os demais desvios, indique impacto e qual caso precisa passar após a correção. A avaliação gera evidência para a decisão, sem promover versões.
