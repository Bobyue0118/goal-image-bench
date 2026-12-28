# Source and asset provenance

This is a new local repository. The implementation reuses existing station assets and the validated deployment clock. The source identifiers below make those pieces traceable. This file does not grant redistribution rights.

| Material | Source |
|---|---|
| `vendor/simple_rua`, `vendor/simple_rua_envs` and clock tests | SimpleRUA revision `6e79545683ad5e5198348d0b886dce1592e2709b`. Adapted camera attachments, controller selection and tests. License and upstream notices in `vendor/licenses/`. |
| Newton controllers, material modules, camera and script audit | Adapted from the local AsPictured workspaces, including the deployment checkout at `e6988e7`. |
| `vendor/yam_arena` | Station and kinematics subset of yam-isaac-lab-arena, sourced from the local archive identified as `bd62771e60320433893bd1d2df0fc79b5ddcd6d1` in the upstream Newton setup notes. The I2RT package notice is `vendor/yam_arena/assets/yam/LICENSE.i2rt`. |
| `src/gib/stations/panda` | AsPictured Newton station export with the custom Linear140 gripper. The mesh bundle derives from the ManiSkill Panda assets. See `vendor/licenses/THIRD_PARTY_NOTICES.md`, `MANISKILL_LICENSE` and `table_textures.csv` in that directory. |

Before public distribution, the project owners must select the repository license and confirm redistribution rights for the upstream code, YAM station covers, Franka and camera meshes and table textures. The original upstream notices refer to some datasets and paths absent from this subset. No task layouts from those datasets are included.
