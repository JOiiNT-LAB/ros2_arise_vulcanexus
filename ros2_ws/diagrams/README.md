# 📊 Diagrammi Architettura ROS2 - LLM App + UR10e

Questa cartella contiene i diagrammi **Mermaid** che descrivono l'integrazione tra i moduli `llm_app` e `ur10e_ros2`.

## 📁 File Disponibili

### 1. `1_architecture_llm_ur10e.md` 🏗️
**Architettura Dettagliata della Sistema**

Mostra:
- Tutti i **nodi ROS2** principali
- Flussi di **comunicazione** tra moduli
- **Servizi** e **topic** utilizzati
- **Stacking** dei componenti (LLM → Executor → IK → Robot)

**Colori**:
- 🟢 Verde: LLM App Skill
- 🟠 Arancio: UR10e Control Stack
- 🟦 Blu: Input utente
- 🟣 Viola: Ollama LLM

---

### 2. `2_workflow_sequence_llm_ur10e.md` 🔄
**Workflow Sequenziale con 4 Scenari**

Descrive il flusso passo-passo per:
1. **🔵 SCENARIO 1** (BLU): Salvataggio di una posa
   - Comando NL → JSON → SavePose Service → Salvataggio JSON
   
2. **🟢 SCENARIO 2** (VERDE): Esecuzione di task
   - Caricamento JSON → TF2 transform → IK solving → Robot execution
   
3. **🟠 SCENARIO 3** (ARANCIO): Controllo gripper
   - Comando gripper → Open/Close
   
4. **🔴 SCENARIO 4** (ROSSO): Cancellazione pose
   - Clear all saved tasks

---

### 3. `3_save_modes_and_ik.md` 📐
**Modalità di Salvataggio e Calcolo IK**

Illustra:
- **3 modalità di salvataggio** (Mode 0/1/2)
- **Pipeline di trasformazione** TF2
- **Dettagli del solver IK** (Pinocchio)
- **Execution flow** completo

**Modalità**:
| Mode | Frame | Uso |
|------|-------|-----|
| 0 | `base_link` | Posizioni assolute fisse |
| 1 | `camera_frame` | Vision-based picking |
| 2 | `aruco_marker_*` | Adaptive tasks |

---

## 🎯 Come Usare i Diagrammi

### Option 1: GitHub (Online)
Se i file sono in un repository GitHub, i diagrammi Mermaid si renderizzano **automaticamente** nel README.

### Option 2: VS Code
1. Installa l'estensione **"Markdown Preview Mermaid Support"**
2. Apri il file `.md` in Preview mode (`Ctrl+Shift+V`)
3. I diagrammi si visualizzeranno live

### Option 3: Editor Online
1. Vai su [mermaid.live](https://mermaid.live)
2. Copia il contenuto del blocco ` ```mermaid ... ``` `
3. Incolla nell'editor online

### Option 4: Esportare come Immagine
```bash
# Con mermaid-cli (richiede Node.js)
npm install -g mermaid-cli
mmdc -i 1_architecture_llm_ur10e.md -o architecture.png
```

---

## 📚 Legenda Codici Colore

### Nodi
| Colore | Significato |
|--------|-------------|
| 🟢 Verde | Componenti attivi (skill, executor) |
| 🟠 Arancio | Robot control stack |
| 🟦 Blu | Input/Output utente o STDIN |
| 🟣 Viola | Componenti ML/IA (Ollama) |
| 🟡 Giallo | Dati critici (pose finale) |
| 🟩 Ciano | Storage e persistenza |

### Frecce
| Tipo | Significato |
|------|-------------|
| → Linea continua | Flusso dati primario |
| ⇄ Doppia direzione | Comunicazione bidirezionale |
| ⇢ Linea tratteggiata | Feedback o risposta |

---

## 🔗 Relazioni Chiave

```
User Input (NL)
    ↓
llm_app (Skill Node)
    ↓
    ├─→ Ollama LLM (convert to JSON)
    ├─→ SavePose Service (mode 0/1/2)
    ├─→ GripperCommand Service
    ├─→ TaskExecutor Service
    └─→ ClearPoses Service
         ↓
    ur10e_ros2 (Control Stack)
         ↓
         ├─→ TaskExecutorNode
         ├─→ IK Solver (Pinocchio)
         └─→ Joint Trajectory Controller
              ↓
         UR10e Robot (Hardware)
```

---

## 📖 Documentazione Correlata

- [skill_impl.py](../src/llm_app/llm_app/skill_impl.py) - Implementazione LLM App
- [task_executor_node_complete.py](../src/ur10e_ros2/ur10e_ros2/task_executor_node_complete.py) - Task Executor
- [ur10e_ik_trajectory_node.py](../src/ur10e_ros2/ur10e_ros2/ur10e_ik_trajectory_node.py) - IK Solver
- [package.xml](../src/llm_app/package.xml) - Dipendenze del pacchetto

---

## 💡 Tips

1. **Capire il flusso**: Leggi prima il file `2_workflow_sequence_llm_ur10e.md` 
2. **Dettagli tecnici**: Vai al file `3_save_modes_and_ik.md` per modalità e transform
3. **Overview**: Consulta `1_architecture_llm_ur10e.md` per vedere come tutto si connette

---

## 📝 Modifiche Future

Per aggiornare i diagrammi:
1. Modifica il blocco `\`\`\`mermaid ... \`\`\`` nel file desiderato
2. Usa [mermaid.live](https://mermaid.live) come editor interattivo
3. Copia il markup aggiornato nel file `.md`
4. Verifica il rendering in VS Code Preview

---

**Ultimo aggiornamento**: 17 Febbraio 2026  
**Autore**: GitHub Copilot  
**Status**: ✅ Completato
