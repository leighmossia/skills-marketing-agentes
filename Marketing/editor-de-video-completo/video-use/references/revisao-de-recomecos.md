# Recomeços curtos e revisão de todo o intervalo

Erro, frase abandonada, autocorreção e repetição podem ocorrer em qualquer ponto do trecho e sem silêncio. Revise todo o interior de cada trecho escolhido, não só abertura e bordas. A transcrição automática pode apagar a tentativa repetida e esticar uma palavra curta sobre dois blocos de fala; confiança alta e nova transcrição do arquivo inteiro não provam fluência.

`helpers/range_hygiene.py` usa `helpers/restart_checks.py` para apontar candidatos. Ele nunca apaga nada: cada alerta pede revisão.

- O detector procura palavras ou começos repetidos, com ou sem pausa, frases truncadas e pausas de 80 a 749 ms junto de fala curta ou palavra esticada. Use os intervalos de voz originais, sem juntar vizinhos.
- Confira o trecho inteiro por audição ou por transcrição de janelas locais sobrepostas. Janelas de 3 a 8 s com sobreposição de 1 a 2 s são um bom começo. Guarde a transcrição original e as evidências.
- Repetição retórica, ênfase, respiração e hesitação natural podem ser conteúdo. Na dúvida, mantenha o material e deixe a aprovação pendente.
- Aprovação genérica não libera o bloqueio. Cada revisão traz a assinatura atual do relatório, quem conferiu, o método, a cobertura do trecho inteiro e as evidências. Cada candidato que fica exige `keep_intentional` com motivo. Erro real se corrige no corte, nunca se marca como resolvido.
- Mudou corte, fonte, palavras ou intervalos de voz, a assinatura perde a validade. Não invente audição nem evidência.

O relatório `verify/range_hygiene.json` traz `restart_review_signature` por trecho e o `id` de cada candidato. Grave a revisão no trecho do EDL, em `restart_review`:

```json
{
  "signature": "assinatura do relatório",
  "checked_by": "quem conferiu",
  "method": "overlapping_window_asr",
  "evidence": ["referência às janelas e à comparação"],
  "coverage": [[10.0, 16.0], [15.0, 20.0]],
  "resolutions": {
    "id do candidato": {
      "decision": "keep_intentional",
      "reason": "ênfase confirmada no contexto",
      "evidence": ["referência específica"]
    }
  }
}
```

`method` aceita `audition` (alguém ouviu) ou `overlapping_window_asr`. A revisão é uma declaração auditável, não uma prova automática de escuta.
