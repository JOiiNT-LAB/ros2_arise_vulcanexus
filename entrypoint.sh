#!/bin/bash
set -e

echo "[ENTRYPOINT] Avvio container ROS 2 con Ollama..."

# Configura PulseAudio per il microfono
export PULSE_SERVER=unix:/run/user/1000/pulse/native
mkdir -p /home/rosuser/.config/pulse
ln -sf /run/user/1000/pulse/native /home/rosuser/.config/pulse/native

# Avvia Ollama server in background
echo "[ENTRYPOINT] Avvio Ollama server..."
ollama serve > /tmp/ollama.log 2>&1 &
sleep 3

# Verifica Ollama
if curl -s http://localhost:11434/api/version > /dev/null; then
    echo "[ENTRYPOINT] ✅ Ollama server attivo!"
else
    echo "[ENTRYPOINT] ⚠️ Ollama non risponde. Controlla /tmp/ollama.log"
fi

# Scarica il modello di llm_app se non esiste
MODEL="${LLM_APP_MODEL:-gemma4:12b}"
if ! ollama list | grep -qF "$MODEL"; then
    echo "[ENTRYPOINT] Scarico modello '$MODEL'..."
    ollama pull "$MODEL" || echo "[ENTRYPOINT] ⚠️ Impossibile scaricare $MODEL"
else
    echo "[ENTRYPOINT] Modello '$MODEL' già presente ✅"
fi

# Source ROS 2
source /opt/ros/humble/setup.bash
# Sunrise's messages (built in the image, see the Dockerfile), before our workspace.
[ -f /opt/sunrise_ws/install/setup.bash ] && source /opt/sunrise_ws/install/setup.bash
if [ -f "/home/rosuser/ros2_ws/install/setup.bash" ]; then
    source /home/rosuser/ros2_ws/install/setup.bash
fi

# Imposta percorsi per Ignition Gazebo (model:// URI resolution)
export IGN_GAZEBO_RESOURCE_PATH=/home/rosuser/ros2_ws/install/ur_description/share:/home/rosuser/ros2_ws/install/robotiq_description/share:$IGN_GAZEBO_RESOURCE_PATH

echo "[ENTRYPOINT] ROS 2 environment attivo!"
echo "----------------------------------------------"

# docker compose up -d non passa comandi (CMD dell'immagine è vuoto): $# resta 0
# e si scende nella shell interattiva, come prima. Un comando esplicito passato a
# `docker run`/`docker compose run` (es. per test one-off) viene invece eseguito
# rispettando l'ambiente ROS/Ollama appena sourcato, invece di essere ignorato.
if [ "$#" -gt 0 ]; then
    exec "$@"
else
    exec bash
fi
