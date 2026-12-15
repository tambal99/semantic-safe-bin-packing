# Third-party components

## IR-BPP (Zhao et al., ACM TOG 2023)

- Repository: https://github.com/alexfrom0815/IR-BPP (MIT License, © 2026 Hang Zhao)
- Pinned commit: `0951c4cccc10695b3d4dfd4f75e301ba51772e82` (git submodule `third_party/IR-BPP`;
  `git submodule update --init` after cloning)
- Citation: H. Zhao, Z. Pan, Y. Yu, K. Xu. Learning Physically Realizable Skills for Online Packing
  of General 3D Shapes. ACM Transactions on Graphics 42(5), Article 165, 2023. arXiv:2212.02094.
- The code is used unmodified. `irbpp_shims/gym` is a minimal stub so that IR-BPP's `tools.py`
  imports under Python 3.11 without installing gym; IR-BPP's gym environment is never used. numpy
  aliases removed in numpy 2 (`np.int`, `np.float`) are restored by the adapter.

### Pretrained weights

Download the released models from the link in the IR-BPP README (Google Drive folder
`IR_BPP_Model`) and place them as

```
third_party/IR-BPP-weights/IR_BPP_Model/kitchen_online.pt
third_party/IR-BPP-weights/IR_BPP_Model/general_online.pt
# (the revised evaluation used kitchen_* for Kitchen and general_* for OPA;
#  SHA-256 of all released checkpoints: results/phase2/data_manifest.csv)
```

(or set `IRBPP_WEIGHTS`). Only these two online location policies are used. The weights are not
redistributed here.
