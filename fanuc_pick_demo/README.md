# FANUC pick demo - etapa 1

Pacote ROS1 para levar o LR Mate 200iD a pose inicial e, depois do feedback de
chegada, solicitar `THUMBS_UP` a mao Inspire 485.

Interfaces: `/joint_states`, `/joint_path_command`,
`/pick_demo/planned_trajectory`, `/pick_demo/state`,
`/pick_demo/hand/request` e `/pick_demo/hand/state`.

## Teste sem movimento

```bash
roslaunch fanuc_pick_demo initial_thumb_test.launch
rostopic pub -1 /pick_demo/command std_msgs/String "data: 'PLAN'"
```

O padrao e dry-run. Nenhuma mensagem vai para `/joint_path_command` e a porta
serial nem e aberta.

## Travas reais

O braco exige `dry_run:=false`, `enable_motion:=true` e um comando
`START:<token>` igual ao `confirmation_token` do launch.

A mao tem uma trava independente e exige simultaneamente:

```text
hand_dry_run:=false
enable_hand:=true
hand_confirmation_token:=MOVE_INSPIRE_485
```

Antes disso, valide em T1 e override baixo: envelope da celula, ferramenta,
payload/TCP, J2/J3, E-stop, cabo USB, porta serial, ID Modbus e pose do joinha.
A pose `[0,0,0,0,1000,1000]` e apenas candidata e deve ser testada gradualmente.

## Painel para ensinar e reproduzir trajetorias

Execute `rosrun fanuc_pick_demo inspire485_slider_gui.py`. O painel combina os
seis sliders da mao com um gravador de trajetoria FANUC. Mova o braco pelo RViz,
ajuste/aplique a mao e clique em **Gravar ponto atual**. Cada ponto guarda o
`/joint_states` medido, os valores e a velocidade da mao e o tempo de pausa.
Os pontos podem ser reordenados, salvos em JSON, carregados e reproduzidos.
**Ir para pose inicial** usa `[0, 0, -45, 0, 45, 0]` graus. Todo movimento
fisico exige marcar a trava e confirmar novamente na caixa de dialogo.

O painel tambem oferece velocidade FANUC de 1 a 100%, velocidade da mao de 1 a
1000, edicao da pausa de cada ponto por duplo clique na coluna **Pausa** e loop
da trajetoria completa. Cada arquivo JSON pode receber um nome e uma tecla. O
botao **Abrir monitor de teclado** lista as trajetorias salvas em
`~/fanuc_pick_trajectories`; com o monitor em foco, a tecla associada executa a
trajetoria inteira. A trava **Habilitar movimento fisico** continua obrigatoria.

O driver aceita `_port:=auto` e identifica o canal FTDI correto por uma leitura
Modbus do ID da mao. Se o USB for reenumerado, uma nova descoberta ocorre antes
da repeticao segura do comando.
