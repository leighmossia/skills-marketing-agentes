---
name: autoria-de-skills
description: "Use quando um procedimento recorrente precisa virar uma skill instalável ou ter seu gatilho corrigido. Entrega sKILL.md com escopo, exemplos de acionamento e fronteiras revisadas."
---

# Autoria de skills

Escreva instruções reutilizáveis para um agente. A configuração do agente e a instalação da skill são trabalhos separados.

1. Parta de um pedido que se repete e identifique as decisões em que o procedimento melhora a execução. Liste o insumo mínimo, a saída observável e os pedidos vizinhos que devem seguir outro fluxo. Compare com as skills instaladas.
2. Crie `<nome>/SKILL.md` com YAML válido, `name` igual à pasta em minúsculas e `description` que descreva o pedido que deve ativá-la. No corpo, coloque a sequência de decisões, condições de parada e uma forma de conferir o resultado.
3. Mantenha anexos fora do corpo e só inclua os necessários, com links relativos e origem autorizada. Retire dados de cliente, segredos e dependências da máquina do autor. Preserve configurações de uma skill existente quando elas estiverem fora do ajuste pedido.
4. Teste o texto com um pedido típico, um pedido vizinho e um pedido típico sem insumo decisivo. Confira se a saída e o encaminhamento fazem sentido. Se o teste foi leitura manual, registre esse alcance.
