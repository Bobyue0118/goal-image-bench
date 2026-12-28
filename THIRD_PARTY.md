# Source and asset provenance

This is a new local repository. The implementation reuses existing station assets and the validated deployment clock. The source identifiers below make those pieces traceable. This file does not grant redistribution rights.

| Material | Source |
|---|---|
| `vendor/simple_rua`, `vendor/simple_rua_envs` and clock tests | SimpleRUA revision `6e79545683ad5e5198348d0b886dce1592e2709b`. Adapted camera attachments, controller selection and tests. License and upstream notices in `vendor/licenses/`. |
| Newton controllers, material modules, camera and script audit | Adapted from the local AsPictured workspaces, including the deployment checkout at `e6988e7`. |
| `vendor/yam_arena` | Station and kinematics subset of yam-isaac-lab-arena, sourced from the local archive identified as `bd62771e60320433893bd1d2df0fc79b5ddcd6d1` in the upstream Newton setup notes. The I2RT package notice is `vendor/yam_arena/assets/yam/LICENSE.i2rt`. |
| `src/gib/stations/panda` | AsPictured Newton station export with the custom Linear140 gripper. The mesh bundle derives from the ManiSkill Panda assets. See `vendor/licenses/THIRD_PARTY_NOTICES.md` and `vendor/licenses/MANISKILL_LICENSE`. |
| `src/gib/stations/panda/oak_*.jpg` | [White Oak Veneer](https://polyhaven.com/a/white_oak_veneer) by Jenelle van Heerden, Poly Haven, [CC0](https://polyhaven.com/license). Unmodified 2K JPG diffuse, OpenGL normal and roughness maps at 0.5 m per repeat. The station UVs align grain with the long edge. |
| ViewerRTX runtime | The lockfile installs NVIDIA OVRTX and OVStage under their respective NVIDIA licenses. |

The YAM linear gripper uses the station STL triangles with separate finishes for the triangular jaws, contact faces and guide rails. Appearance references are the [I2RT Linear 4310](https://doc.i2rt.com/products/end-effectors) and [Franka Hand](https://franka.de/franka-hand). Linear140 remains a custom 140 mm gripper. Its colours are an approximation. The wrist-mounted [D415](https://www.realsenseai.com/product-family/d415-family/) visual housing was rebuilt to the original mesh bounds. No manufacturer photographs are packaged.

Before public distribution, the project owners must select the repository license and confirm redistribution rights for the upstream code, YAM station covers, Franka and camera meshes. The original upstream notices refer to some datasets and paths absent from this subset. No task layouts from those datasets are included.
