# NOTICE: three.js in `engines/canvas-film/three/`

This folder is canvas-film's Three.js layer. `bin/vh new … --engine canvas-film --three` copies all of it into a project as `three/`, so the licence below travels with the code.

- `layer.js` is this repository's own (MIT, [`../../../LICENSE`](../../../LICENSE)).
- `build/` and `addons/` are files of **three.js 0.186.1** (r186), copied byte for byte from the npm package `three@0.186.1` (tarball shasum `6d50f70c2c437f844179bbb56d6f5b774e1ca38a`, integrity `sha512-blFeqb49wRCSGUGj7gtpfnSGHy2lwDk94RhUmS1c/hTby70kvChbWpkJ4Pm1390LqzzvTmzgXKHPEafJwCb8jA==`). Copyright © 2010-2026 three.js authors, MIT License: the licence, byte for byte from the package's `LICENSE`, is [`LICENSES/MIT-three.js.txt`](LICENSES/MIT-three.js.txt).

| File here | In the package | sha256 |
|---|---|---|
| `build/three.module.js` | `build/three.module.js` | `9052042d676cb0fdc1ddfefe193053f34b7ac0513a616fdac4535d49987812ea` |
| `build/three.core.js` | `build/three.core.js` | `9edde002b066a9a05676a6127f67735b62baf399bdea529f2f7e31657da769e6` |
| `addons/loaders/GLTFLoader.js` | `examples/jsm/loaders/GLTFLoader.js` | `131c0f78c01d19368ae495caa65b3adaa10487810a36a05bb5901b769a35ac16` |
| `addons/utils/BufferGeometryUtils.js` | `examples/jsm/utils/BufferGeometryUtils.js` | `9fb63427ce6641fa14fd0baff9cc4d1b5f9c3d85fd084bf2e90e803c44ec1797` |
| `addons/utils/SkeletonUtils.js` | `examples/jsm/utils/SkeletonUtils.js` | `b1632a703206c3d830de9fcbe515696770d04b71a15ee6b50afa6d2c3298c86f` |
| `addons/environments/RoomEnvironment.js` | `examples/jsm/environments/RoomEnvironment.js` | `55f466192cc84298755a424c5e040345006b2ee1455589b3b54126c2ea4123f4` |
| `addons/loaders/HDRLoader.js` | `examples/jsm/loaders/HDRLoader.js` | `0986b578f9acd14cec74e5ee85e07f45e681b40bcd229a601a0391201f9b5ff1` |
| `addons/loaders/EXRLoader.js` | `examples/jsm/loaders/EXRLoader.js` | `1355b32a2ee1226bffd0f96558f3d21e300832813ab70d51ec971025ebc34d5d` |
| `addons/libs/fflate.module.js` | `examples/jsm/libs/fflate.module.js` | `209a4412eb48ce609edb4391992a792ffcc3983d30ee7e2b0b89a8c470f3cd8a` |
| `addons/postprocessing/EffectComposer.js` | `examples/jsm/postprocessing/EffectComposer.js` | `4e079a5886152d7e529a59aef644e968ab4d32c6a33ce016b36bf29b2eac26f7` |
| `addons/postprocessing/Pass.js` | `examples/jsm/postprocessing/Pass.js` | `444b409c235ead986893c472e720da1b779a56985c7d10b279c7944b52bd61c5` |
| `addons/postprocessing/RenderPass.js` | `examples/jsm/postprocessing/RenderPass.js` | `817f6c3cdcd0fd41515d112359ea0532568eefb5aabd3b33903957ebca1b8a6a` |
| `addons/postprocessing/ShaderPass.js` | `examples/jsm/postprocessing/ShaderPass.js` | `e2500a5913b26bbf5148ceaae644c6edcff06a18b01494ee37bf856353d2ab9d` |
| `addons/postprocessing/MaskPass.js` | `examples/jsm/postprocessing/MaskPass.js` | `7cd08eee9d5d6f5578beaddbdcbe9c384f6873810af27f22ab7db3ceeb127aa3` |
| `addons/postprocessing/OutputPass.js` | `examples/jsm/postprocessing/OutputPass.js` | `02e4a261af34de71338185e9e87f0cbe5cba9115608d984363e1269dec1d2272` |
| `addons/postprocessing/UnrealBloomPass.js` | `examples/jsm/postprocessing/UnrealBloomPass.js` | `ba8f2fcadfa6588384c9473498f974d81d120f02f0e63a0e59c265202a006b5a` |
| `addons/postprocessing/BokehPass.js` | `examples/jsm/postprocessing/BokehPass.js` | `5b9b0bc5cee6e24b2417da95f40eb2d178943c2ffbacbc4c2993a89d0597bfb3` |
| `addons/postprocessing/GTAOPass.js` | `examples/jsm/postprocessing/GTAOPass.js` | `a277f848d1035c751c54d9706e579aeb74689126ced25723e53d52ac3f26f445` |
| `addons/shaders/CopyShader.js` | `examples/jsm/shaders/CopyShader.js` | `a33057d5ac91c43304c186ac0e8816e62bb2ed471d3a00ff3018dfd5c0389718` |
| `addons/shaders/OutputShader.js` | `examples/jsm/shaders/OutputShader.js` | `353479f77a8d7e2629d49ccac9fc2f5dbfdda5442e0adf867b00377a2fcb0cb2` |
| `addons/shaders/LuminosityHighPassShader.js` | `examples/jsm/shaders/LuminosityHighPassShader.js` | `5044f780b6e6cf863947f64c36fe1587132f7fbe395ada863cd1e5f0388dcf1e` |
| `addons/shaders/BokehShader.js` | `examples/jsm/shaders/BokehShader.js` | `bd8525158e3574a803f2e2ce5d5e263349a80ee41bf789e71446b9caa256aa9a` |
| `addons/shaders/GTAOShader.js` | `examples/jsm/shaders/GTAOShader.js` | `cdea7be60452f61105375d2c18e4da2e8ce7b39a89246b1bb8fbf79319d58cfd` |
| `addons/shaders/PoissonDenoiseShader.js` | `examples/jsm/shaders/PoissonDenoiseShader.js` | `61da074a9ad8b2139dd164c96b8b62c299f056ce06c216e1f707c5151d997602` |
| `addons/geometries/RoundedBoxGeometry.js` | `examples/jsm/geometries/RoundedBoxGeometry.js` | `c5feab96123858ed8823c889b238dc8734adab7e760e3cfd21e7f3f2f3e348e3` |
| `addons/geometries/ParametricGeometry.js` | `examples/jsm/geometries/ParametricGeometry.js` | `f25b69d9f8a5a7f8e206bb151875609349dabaf9bd81830779033ed2521e8a7a` |
| `addons/math/ImprovedNoise.js` | `examples/jsm/math/ImprovedNoise.js` | `d3821241e25bf0c8bfc13cec941924573bbaaf8f599a4fa07d60664b97832b39` |
| `addons/math/SimplexNoise.js` | `examples/jsm/math/SimplexNoise.js` | `4b1455617135e6b477de76244de07547d95570643379b72f4758e50161b06072` |
| `addons/math/MeshSurfaceSampler.js` | `examples/jsm/math/MeshSurfaceSampler.js` | `a70ab7a8f28b96cd51f09b7c4d5987167bdc23b91b2a26134766a180751aee43` |
| `addons/objects/Sky.js` | `examples/jsm/objects/Sky.js` | `34121b60a3bd9adc004a5a637f6135e9d2b72757eeb9e476ae1988fe2db6a9fb` |
| `addons/objects/Reflector.js` | `examples/jsm/objects/Reflector.js` | `57836df976f02a474b2dcfbb6609bca8bde0ccc6e77159ad8e418fa11c065d3b` |

`addons/libs/fflate.module.js` is **fflate 0.8.2** as three.js ships it (EXRLoader reads compressed EXRs with it): Copyright (c) 2023 Arjun Barrett, MIT License; its licence, byte for byte from the fflate repository at tag `v0.8.2`, is [`LICENSES/MIT-fflate.txt`](LICENSES/MIT-fflate.txt).

The addons import `three` by name; the project's `film.html` maps it to `./three/build/three.module.js` (its import map), so they load unchanged. Another addon a film needs comes from the same version (`npm pack three@0.186.1`) into `three/addons/` at the path it has under `examples/jsm/`, with a row here. A new version replaces every file at once, gets new rows, and the Three.js layer's test in `tools/ci.sh` run again; `tools/modules.json` pins the version.
