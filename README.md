# FANUC LR Mate e Inspire 485

Dois projetos de robótica com um braço FANUC LR Mate 200iD/7L e uma mão Inspire 485. O **pick and place** ensina e reproduz sequências de manipulação. O **Jokenpô** usa uma câmera RealSense para reconhecer o gesto do jogador e responder com a mão robótica.

| Projeto | Como funciona | Onde começar |
| --- | --- | --- |
| **Pick and place** | O painel grava as juntas medidas do braço e a configuração da mão em cada ponto. Os pontos podem ser editados, salvos em JSON e reproduzidos como uma sequência. O lançamento inicial também permite inspecionar uma trajetória em dry-run. | [Operação e código do pick and place](fanuc_pick_demo/README.md) |
| **Pedra, papel e tesoura** | A RealSense captura o jogador, o MediaPipe extrai pontos da mão e um Transformer classifica a sequência. O ROS sincroniza a contagem, o braço e a resposta da Inspire. | [Fluxo da rodada e código do Jokenpô](jokenpo/README.md) |

## Arquitetura

```mermaid
flowchart LR
    Pick["Painel e coordenador de pick and place"] --> ROS["ROS Noetic"]
    Camera["RealSense D435i"] --> Vision["MediaPipe e PyTorch"]
    Vision --> Bridge["rosbridge"]
    Bridge <--> ROS
    Game["Interface e controle do Jokenpô"] <--> ROS
    ROS --> Arm["FANUC via ROS-Industrial"]
    ROS --> Hand["Inspire 485 via Modbus RTU"]
```

## Estrutura do repositório

| Caminho | Responsabilidade |
| --- | --- |
| [`fanuc_pick_demo/`](fanuc_pick_demo/) | Pacote Catkin com o coordenador, o painel PyQt5, a interface ROS da mão e o lançamento em dry-run |
| [`fanuc_pick_project/`](fanuc_pick_project/) | Utilitário Inspire 485 e testes independentes do ROS |
| [`jokenpo/`](jokenpo/) | Reconhecimento, coleta e treino de gestos, contagem e controle da rodada |
| [`patches/`](patches/) | Alteração local do driver FANUC registrada em relação ao upstream |
| [`docs/`](docs/) | Guia de desenvolvimento e instalação |
| [`tools/`](tools/) | Utilitários de diagnóstico e scripts da instalação original |

## Desenvolvimento

O teste mais rápido roda em Python puro, sem ROS e sem hardware:

```bash
cd fanuc_pick_project
python3 -m unittest discover -s tests -v
python3 scripts/thumbs_up.py
```

O [guia de desenvolvimento](docs/desenvolvimento.md) mostra como validar cada componente e onde continuar o trabalho. Para instalar em outro computador, consulte o [guia do Ubuntu 24.04](docs/ubuntu-24.04.md). Os modelos, dados de treino e trajetórias da célula são distribuídos no pacote local de transferência.
