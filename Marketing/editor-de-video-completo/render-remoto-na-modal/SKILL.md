---
name: render-remoto-na-modal
description: "Renderiza na Modal, um servidor alugado por segundo, a montagem final pesada de um vídeo, com teto de gasto conferido antes de cada render, conferência do arquivo na volta e parada segura. Use quando o render local sobrecarregaria o computador ou quando vários vídeos precisarem rodar ao mesmo tempo."
---

# Render remoto na Modal

A [Modal](https://modal.com) aluga computadores por segundo. O script `scripts/render.sh` manda o projeto, roda lá o mesmo comando que você rodaria aqui e traz o vídeo conferido por md5 (uma impressão digital do arquivo). O ganho é aliviar o seu computador e permitir vários renders ao mesmo tempo, não acelerar um vídeo isolado. Preparo leve (recorte, medição, transcrição, checagem) continua local.

**É pago.** O dono da conta define o teto do mês. Sem teto definido, o script não renderiza. A Modal costuma dar um crédito mensal: confira o valor atual em [modal.com/pricing](https://modal.com/pricing).

## Instalar uma vez
Funciona em Linux e macOS, com Python 3.11 ou mais novo.

1. Crie uma conta na Modal.
2. `bash scripts/instalar.sh` cria o ambiente fora da pasta da skill.
3. Chaves: `scripts/modal.sh token new` abre o navegador e guarda o login em `~/.modal.toml`. Em servidor, crie um token no painel da Modal e use as variáveis `MODAL_TOKEN_ID` e `MODAL_TOKEN_SECRET`, ou uma pasta privada com dois arquivos com esses nomes, indicada em `RENDER_CHAVES_DIR`.
4. Teto do mês em dólares: `export RENDER_TETO_USD=<valor definido pelo dono da conta>`.
5. Configure também um limite de gasto no painel da Modal. O teto do script só vale para renders feitos por ele.
6. `scripts/render.sh --gasto` mostra o gasto do mês e confirma que a conexão funciona.

O primeiro render demora mais, porque a Modal monta a máquina com ffmpeg, Chrome, Node e HyperFrames.

## Procedimento
1. Confirme que o material pode sair do computador. Cliente, contrato e dados pessoais contam; na dúvida, pergunte.
2. Confira o gasto do mês com `--gasto` antes de começar um lote.
3. Confira o espaço livre no disco para o arquivo que vai voltar.
4. Veja o que subiria e o pior custo, sem gastar:

```bash
scripts/render.sh --so-listar --video "meu-video" --etapa montagem --projeto /caminho/do/projeto \
  --inclui scripts --inclui media --comando "python3 scripts/montar.py out/v1.mp4" --saida out/v1.mp4
```

5. Passe em `--inclui` só o que o comando usa. Menos envio é menos espera. Sem `--inclui`, vai o projeto inteiro, e acima de 3 GB o script recusa.
6. Rode sem `--so-listar`. Render longo: `setsid nohup scripts/render.sh ... > render.log 2>&1 &` (Linux) e acompanhe o log.
7. Antes de escalar, faça um render de teste e compare com o mesmo render local. Só confie depois de ver que o resultado sai igual.
8. Comece com poucos renders ao mesmo tempo (`RENDER_VAGAS`, padrão 2) e aumente depois de medir tempo e custo.
9. O script confere o md5 na volta e nunca sobrescreve: se a saída já existe, ele recusa antes de gastar. Use um nome novo por versão.
10. Para interromper, use `kill` comum, que para também o trabalho remoto. **Nunca use `kill -9`:** o render continua lá, gastando, até acabar ou bater o limite de minutos, e o custo fica sem registro. Se acontecer: `scripts/modal.sh app list` e `scripts/modal.sh app stop ID --yes`.

## Opções principais
| Opção | Para que serve |
|---|---|
| `--saida` | arquivo gerado; repita para vários |
| `--extra` | arquivo ou pasta fora do projeto |
| `--destino` | outra pasta local para as saídas |
| `--nucleos`, `--gib`, `--minutos` | tamanho da máquina e limite de tempo (padrão 2, 4 GiB e 30 min) |
| `--gasto` | só mostra o gasto do mês |

| Variável | Para que serve |
|---|---|
| `RENDER_TETO_USD` | teto do mês; obrigatória |
| `RENDER_VAGAS` | renders ao mesmo tempo neste computador |
| `RENDER_PRECO_NUCLEO`, `RENDER_PRECO_GIB` | preço por hora usado na estimativa; atualize pela página de preços |
| `RENDER_DISCO_MIN_GB` | espaço livre que deve sobrar no disco (padrão 5) |
| `RENDER_FFMPEG_DIR` | pasta com `ffmpeg` e `ffprobe` estáticos de Linux, para usar a mesma versão daqui |
| `RENDER_FONTES` | pastas de fontes a levar, separadas por `:`; só fontes que você tem licença para usar |
| `RENDER_HYPERFRAMES`, `RENDER_NODE`, `RENDER_PIP` | versões do HyperFrames e do Node, e pacotes Python da máquina remota |
| `RENDER_ESTADO` | pasta do registro de custos (padrão `~/.local/state/render-remoto`) |
| `RENDER_FUSO` | fuso horário da máquina remota |

## Como o teto funciona
- Antes de cada render, o script soma o gasto do mês, o pior caso dos renders em curso e o pior caso deste. Se passar do teto, recusa.
- Cada render vira uma linha em `custos.tsv`, na pasta de `RENDER_ESTADO`, com o custo **estimado**. O contador da Modal atrasa alguns minutos, por isso vale o maior número entre ele e o registro local. O mês vira em UTC.
- O agente não muda o teto por conta própria. Só o dono do orçamento define esse valor.

## Regras
- Não coloque chave no chat nem em arquivo do projeto. Chave que apareceu numa conversa deve ser trocada.
- O script recusa arquivos com cara de segredo (`.env`, `credentials*.json`, `.pem`), mas não reconhece todos. Confira a lista de `--so-listar`.
- Os arquivos são apagados do volume remoto no fim. Sobra de uma queda é apagada no render seguinte. O volume `render-remoto` é só deste script e de um computador por vez: dois computadores na mesma conta podem apagar o trabalho um do outro.
- Não use render remoto para tarefa leve: envio e fila custam mais que o ganho.

## Como entregar e conferir
- Verifique duração, resolução e quadros por segundo do arquivo com `ffprobe`.
- Compare o áudio com a versão local, por md5 ou medição de volume.
- Relate arquivo, md5, tempo, custo, total do mês e o que não foi conferido.
- Se falhar, relate o erro literal e confira o gasto antes de tentar de novo.
