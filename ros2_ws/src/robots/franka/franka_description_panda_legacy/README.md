# franka_description_panda_legacy

URDF/meshes con naming `panda_*` per il Franka Research 3 **fisico**, estratti
da `frankarobotics/franka_ros2` al tag `v0.1.8` (percorso `franka_description/`
bundlato in quel tag).

## Perché esiste

Il robot reale è pilotato da un bring-up `franka_ros2 v0.1.8` / `libfranka
0.13.0` su un PC real-time separato, pinnato a quella versione per
compatibilità col firmware del Control Box (System 5.3.0 / Server 6). Quella
versione usa il naming vecchio `panda_joint1..7` / `panda_link0..8` /
`panda_hand_tcp` — il naming `fr3_*` non esiste ancora in quel firmware.

Il submodule `franka_description` di questo repo (tag `1.6.1`, usato dal
profilo Gazebo `fr3.yaml`) non può generare quel naming: l'argomento
`robot_type` in `fr3.urdf.xacro` è hardcoded a `"fr3"` per la costruzione dei
link/joint, e non esiste alcuna definizione robot `panda` in quel submodule.

Questo pacchetto locale (non-submodule) colma il divario: è usato **solo**
dal profilo `generic_arm_controller/config/robots/fr3_real.yaml`, per
costruire il modello cinematico (Pinocchio, IK/FK) che deve combaciare col
naming dei giunti pubblicato dal bring-up reale su `/joint_states`.

## Cosa contiene / cosa NON contiene

- `robots/panda_arm.xacro`, `robots/hand.xacro` — copie verbatim (a parte i
  path `package://...` in `hand.xacro`, corretti per il nuovo nome pacchetto)
  di quelle in `franka_ros2@v0.1.8:franka_description/robots/`.
- `robots/panda_kinematic.urdf.xacro` — **nuovo**, non presente in v0.1.8:
  xacro minimale che include solo braccio + mano (niente
  `panda_arm.ros2_control.xacro`/hardware interface — quelle vivono sul PC
  real-time, qui serve solo la cinematica per Pinocchio).
- `meshes/visual/*.dae` — mesh visive originali di v0.1.8.

## Manutenzione

Non aggiornare da upstream: il naming `panda_*` deve restare identico a
quello del bring-up reale finché quel bring-up resta pinnato a `franka_ros2
v0.1.8`. Se in futuro il firmware del Control Box viene aggiornato e il
bring-up reale passa a un `franka_ros2` più recente con naming `fr3_*`,
questo pacchetto diventa superfluo — usare direttamente il submodule
`franka_description` esistente con il profilo `fr3.yaml`.
