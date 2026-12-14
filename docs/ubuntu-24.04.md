# Transferência para Ubuntu 24.04

## Arquivos

Extraia o pacote de transferência em uma pasta nova no Ubuntu. O pacote contém o código, os modelos e dados do Jokenpô e as trajetórias atuais. Se usar Git para obter o código, copie também do pacote os arquivos abaixo. Os caminhos são relativos à raiz do projeto.

- `jokenpo/vision/transformer_model.pt` e `jokenpo/vision/models/hand_landmarker.task` para o jogo.
- `jokenpo/vision/dataset.json`, `jokenpo/vision/sequence_dataset.json` e `jokenpo/vision/gesture_model.pkl` para treino e classificação anteriores.
- `trajectories/` para as cinco trajetórias gravadas. Transfira o diretório para `~/fanuc_pick_trajectories` no ambiente que rodará o painel ROS. Confira cada trajetória em simulação antes de usá-la em outra célula.

## Visão no Ubuntu 24.04

Execute na raiz do projeto. As versões correspondem ao ambiente Python 3.12 de origem, em x86-64.

```bash
sudo apt install python3-venv libgl1 libglib2.0-0t64 fonts-dejavu-core
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r jokenpo/vision/requirements.txt
python -m pip install --index-url https://download.pytorch.org/whl/cpu 'torch==2.12.0+cpu'
```

Conecte a D435i ao Ubuntu e teste a captura com `python jokenpo/vision/capture_test.py`. Se o Linux listar a câmera e o SDK não conseguir abri-la com o seu usuário, configure as regras udev conforme as [instruções do librealsense](https://github.com/IntelRealSense/librealsense/blob/master/doc/installation.md).

## ROS Noetic na VM Ubuntu 20.04

Use uma VM com interface gráfica para executar RViz, o painel de trajetórias e a UI do jogo. Instale o ROS Noetic Desktop Full e execute, na VM, com uma cópia do repositório:

```bash
sudo apt install python3-catkin-tools python3-rosdep python3-tk python3-pyqt5 python3-serial \
  ros-noetic-industrial-core ros-noetic-moveit ros-noetic-rosbridge-server
mkdir -p ~/fanuc_ws/src
repo="$(pwd -P)"
ln -s "$repo/fanuc_pick_demo" ~/fanuc_ws/src/fanuc_pick_demo
git clone https://github.com/ros-industrial/fanuc.git ~/fanuc_ws/src/fanuc
git -C ~/fanuc_ws/src/fanuc checkout d8f42bd73584b255df87098395512538882caea1
source /opt/ros/noetic/setup.bash
cd ~/fanuc_ws
# Execute sudo rosdep init uma vez, caso o rosdep ainda esteja sem configuração.
rosdep update --include-eol-distros
rosdep install --from-paths src --ignore-src --rosdistro noetic -y
catkin build fanuc_pick_demo fanuc_lrmate200id7l_moveit_config
source devel/setup.bash
```

A revisão acima veio do workspace original. O arquivo `patches/fanuc-driver-j23.patch` registra a alteração local de acoplamento J2/J3 em velocidade e aceleração. A decisão de aplicá-la à instalação física depende da revisão e validação da configuração da célula.

Abra cada terminal ROS com `source ~/fanuc_ws/devel/setup.bash`.

### Pick and place em dry-run

Em um terminal da VM, execute `roslaunch fanuc_pick_demo initial_thumb_test.launch`. O planejamento precisa ler `/joint_states`. Use o simulador indicado adiante ou, em um ROS master isolado com o controlador desconectado, publique juntas fictícias em um segundo terminal:

```bash
rostopic pub -r 5 /joint_states sensor_msgs/JointState \
  "{name: [joint_1, joint_2, joint_3, joint_4, joint_5, joint_6], position: [0, 0, 0, 0, 0, 0]}"
```

Solicite o planejamento em outro terminal:

```bash
rostopic pub -1 /pick_demo/command std_msgs/String "data: 'PLAN'"
rostopic echo -n 1 /pick_demo/planned_trajectory
```

O painel pode ser aberto com `rosrun fanuc_pick_demo inspire485_slider_gui.py`. Os detalhes da interface e das travas estão no [README do pacote](../fanuc_pick_demo/README.md).

### Jokenpô em simulação

Execute estes comandos em terminais separados da VM. Substitua `/caminho/para/fanuc` pelo caminho real do repositório na VM. Deixe o controlador e a mão física desconectados nesta etapa.

Para ouvir a contagem da interface do jogo no Linux, instale `sox` e configure a saída de áudio da VM.

```bash
roslaunch fanuc_lrmate200id7l_moveit_config moveit_planning_execution.launch sim:=true
roslaunch rosbridge_server rosbridge_websocket.launch address:=127.0.0.1
roslaunch fanuc_pick_demo initial_thumb_test.launch
python3 /caminho/para/fanuc/jokenpo/ros/jokenpo.py
python3 /caminho/para/fanuc/jokenpo/ros/jokenpo_ui.py
```

No Ubuntu 24.04, abra um túnel para o rosbridge. Use o usuário e o IP da VM, que precisa ter SSH disponível.

```bash
ssh -N -L 127.0.0.1:9090:127.0.0.1:9090 usuario@ip-da-vm
```

Da raiz do projeto no host, ative o ambiente virtual em cada terminal e inicie a visão e o visualizador:

```bash
JOKENPO_HAND_MODE=usb python -u jokenpo/vision/run.py
JOKENPO_VIEW_FRAME="$PWD/jokenpo/vision/frames/frame.png" python -u live_camera_view.py
```

Pressione espaço na janela da câmera para iniciar a rodada. A visão usa a RealSense no host e envia a identificação do gesto via rosbridge. O controlador Inspire na VM permanece em dry-run.

## Validação na célula

A instalação física depende da rede da célula, da configuração do controlador do FANUC LR Mate 200iD/7L e da ligação USB/RS-485 da mão Inspire. Confirme a conectividade do controlador, o caminho serial estável em `/dev/serial/by-id` quando disponível, o ID Modbus e a permissão do usuário sobre a porta. Se a mão ficar na VM, encaminhe o dispositivo USB para a VM. Valide TCP, payload, acoplamento J2/J3, limites, parada de emergência e trajetórias com a equipe da célula antes de habilitar movimento.
