# Desenvolvimento

## Escolha o nível de validação

| Alteração | Como verificar | Resultado esperado |
| --- | --- | --- |
| Driver Inspire sem ROS | Em `fanuc_pick_project/`, execute `python3 -m unittest discover -s tests -v` e `python3 scripts/thumbs_up.py`. | Os testes passam e o utilitário imprime a operação que faria em dry-run. |
| Coordenador de pick | Suba o lançamento padrão, forneça `/joint_states` simulados e envie `PLAN`. Consulte [o roteiro de dry-run](ubuntu-24.04.md#pick-and-place-em-dry-run). | O estado muda para `DRY_RUN_PLANNED` e a saída aparece em `/pick_demo/planned_trajectory`. |
| Painel de trajetórias | Abra o painel com RViz e o simulador. Grave pontos, altere a pausa, salve e reabra o JSON. | A ordem, as juntas, as posições da mão, as pausas e o atalho são recuperados. |
| Câmera e modelos | No ambiente de visão, valide a captura com `python jokenpo/vision/capture_test.py` e confirme que o modelo MediaPipe e o checkpoint PyTorch carregam. | A RealSense salva um quadro e os arquivos de modelo correspondem à arquitetura em uso. |
| Rodada completa | Siga [a simulação do Jokenpô](ubuntu-24.04.md#jokenpô-em-simulação) e observe a ordem dos eventos da rodada. | A contagem chega ao Pô, o braço simulado muda de estado e a classificação chega à interface. |

Somente depois da simulação, siga o procedimento de validação da célula descrito no [guia de instalação](ubuntu-24.04.md#validação-na-célula).

## Interfaces ROS compartilhadas

| Interface | Tipo | Contrato |
| --- | --- | --- |
| `/joint_states` | `sensor_msgs/JointState` | Feedback de posição por nome de junta. |
| `/joint_path_command` | `trajectory_msgs/JointTrajectory` | Entrada de trajetórias no ROS-Industrial, usada pelos coordenadores quando comandam o braço. |
| `/pick_demo/planned_trajectory` | `trajectory_msgs/JointTrajectory` | Saída para inspecionar a trajetória calculada pelo coordenador de pick. |
| `/pick_demo/hand/request` | `std_msgs/String` | Pedido de um gesto conhecido, como `THUMBS_UP`. |
| `/pick_demo/hand/joint_command` | `std_msgs/Float64MultiArray` | Seis posições nos canais da Inspire seguidas de um sétimo elemento que define a velocidade. |
| `/pick_demo/hand/state` | `std_msgs/String` | Estado e resultado reportados pelo nó da mão. |
| `/jokenpo/play_now` | `std_msgs/Empty` | Marca o Pô para o nó do braço e para a visão. |
| `/jokenpo/robot_state` | `std_msgs/String` | Fase da rodada reportada pelo coordenador do braço. |
| `/Acao_Mao` | `std_msgs/String` | Resultado publicado pela visão para a interface durante a rodada. |

O pacote contém duas implementações ligadas à Inspire. A implementação em `fanuc_pick_demo/src/fanuc_pick_demo/inspire485.py` é usada pelo robô através do ROS. A implementação em `fanuc_pick_project/inspire485/hand.py` atende ao utilitário independente e aos testes unitários desse utilitário. Uma alteração no protocolo pode exigir verificação das duas.

## Continuação do projeto

- **Pick and place.** Versionar exemplos de trajetórias de simulação e documentar as referências de TCP, aproximação, pega e retirada da aplicação pretendida. Os pontos salvos refletem a montagem da célula de origem.
- **Jokenpô.** Registrar a precisão em rodadas separadas do treino e conferir a latência entre o evento de jogada, a classificação e a resposta da mão.
- **Integração.** Registrar a sequência completa dos tópicos do jogo em simulação e guardar um procedimento reproduzível para validar a célula depois de mudanças no driver ou no controlador.
