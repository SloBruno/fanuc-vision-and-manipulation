# Projetos FANUC e Inspire 485

| Projeto | Código | Estado |
| --- | --- | --- |
| Pick and place | [Pacote ROS](fanuc_pick_demo/) e [utilitário Inspire 485](fanuc_pick_project/) | Planejamento da pose inicial, painel para ensinar, editar e reproduzir trajetórias e teste de joinha. A rotina completa usa trajetórias ensinadas na célula. |
| Pedra, papel e tesoura (Jokenpô) | [Visão](jokenpo/vision/) e [nós ROS](jokenpo/ros/) | Captura RealSense, reconhecimento com MediaPipe e PyTorch, interface do jogo e integração com o braço e a mão. |

O [guia de transferência](docs/ubuntu-24.04.md) cobre os arquivos locais, a instalação da visão no Ubuntu 24.04 e os comandos de teste e simulação. O braço ainda usa ROS 1 Noetic, Catkin e MoveIt 1. O guia usa uma VM Ubuntu 20.04 para conservar esse ambiente no computador de destino. O ROS Noetic chegou ao fim de suporte em maio de 2025. [Comunicado da Canonical](https://ubuntu.com/blog/ros-noetic-is-eol-take-action-to-maintain-fleet-security)

Os lançadores da raiz com dependências de WSL pertencem à instalação original do Windows. Os dados de treino, pesos treinados, modelo MediaPipe e trajetórias salvas são transferidos com os arquivos locais.

## Teste unitário do Inspire 485

A partir da raiz, sem câmera, porta serial ou ROS:

```bash
cd fanuc_pick_project
python3 -m unittest discover -s tests
python3 scripts/thumbs_up.py
```
