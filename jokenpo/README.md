# Pedra, papel e tesoura

O Jokenpô sincroniza a revelação do gesto do jogador com a contagem da interface e o movimento do robô. No modo USB, a mão Inspire recebe a resposta do jogo pelo mesmo nó ROS usado no pick and place.

## Fluxo de uma rodada

```mermaid
sequenceDiagram
    actor P as Jogador
    participant U as Interface e visualizador
    participant R as Nó do braço
    participant V as Visão
    participant M as Nó da mão
    P->>U: Pressiona Espaço
    U->>R: /jokenpo/space_pressed
    R-->>U: AT_ZERO
    U->>U: Contagem Jô, Ken, Pô
    U->>R: /jokenpo/play_now
    U->>V: /jokenpo/play_now via rosbridge
    V-->>U: Gesto em /Acao_Mao
    V->>M: Resposta pela interface USB
    R-->>U: Estado da pose de jogo
```

| Componente | Código | Responsabilidade |
| --- | --- | --- |
| Interface da rodada | [`jokenpo_ui.py`](ros/jokenpo_ui.py) | Exibe a contagem, publica o evento de jogada e acompanha o estado do braço |
| Coordenador do braço | [`jokenpo.py`](ros/jokenpo.py) | Lê as juntas, envia trajetórias e espera o feedback de chegada |
| Reconhecimento | [`run.py`](vision/run.py) e [`features.py`](vision/features.py) | Captura vídeo, normaliza 21 pontos da mão em relação ao pulso, classifica a sequência e estabiliza a decisão entre quadros |
| Modelo | [`model_def.py`](vision/model_def.py) | Transformer em PyTorch com 63 entradas por quadro e três classes na ordem pedra, papel e tesoura |
| Resposta do jogo | [`hand_control.py`](vision/hand_control.py) e [`inspire485_hand_node.py`](../fanuc_pick_demo/scripts/inspire485_hand_node.py) | Seleciona o gesto que vence a jogada e traduz os pedidos em comandos da Inspire |
| Janela da câmera | [`live_camera_view.py`](../live_camera_view.py) | Lê o último quadro processado e mostra o estado da rodada sem abrir uma segunda captura |

## Dados e treino

O reconhecimento da rodada carrega `transformer_model.pt` e `models/hand_landmarker.task`, relativos a `vision/`. A coleta temporal está em [`collect_sequence.py`](vision/collect_sequence.py) e [`collect_transitions.py`](vision/collect_transitions.py). O treinamento está em [`train_transformer.py`](vision/train_transformer.py), que lê `sequence_dataset.json` e grava `transformer_model.pt`. Guarde a versão atual do checkpoint antes de treinar para poder comparar os resultados.

O classificador por quadro foi mantido para experimentos com [`collect_dataset.py`](vision/collect_dataset.py), [`train.py`](vision/train.py) e [`classify.py`](vision/classify.py).

## Configuração da integração

| Variável | Uso |
| --- | --- |
| `ROSBRIDGE_HOST`, `ROSBRIDGE_PORT` | Endereço do rosbridge. O padrão é `127.0.0.1:9090`. |
| `JOKENPO_HAND_MODE=usb` | Direciona os gestos ao nó da Inspire pelo ROS. |
| `JOKENPO_CAMERA_FRAME` | Origem opcional para ler um arquivo de imagem atualizado por outro processo. |
| `JOKENPO_VIEW_FRAME` | Caminho do quadro processado para o visualizador. Com a estrutura deste repositório, use `jokenpo/vision/frames/frame.png`. |

Veja o [guia de desenvolvimento](../docs/desenvolvimento.md) para validar as partes separadamente e o [guia do Ubuntu](../docs/ubuntu-24.04.md) para montar a simulação.
