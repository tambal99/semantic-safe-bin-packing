# Third-party notices

## IR-BPP

Portions of `src/semantic_packing/packing/packer.py` (heightmap ray casting, valid-position
computation and the DBLF / FirstFit / HM scoring formulas) are ports of IR-BPP
(https://github.com/alexfrom0815/IR-BPP). IR-BPP itself is used unmodified as a git submodule by
`src/semantic_packing/baselines/ir_bpp_adapter.py`.

```
MIT License

Copyright (c) 2026 Hang Zhao

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Datasets (not redistributed)

- YCB object set: CC BY 4.0, https://www.ycbbenchmarks.com/
- Objaverse 1.0 objects (OPA-Pack-derived set): individual Creative Commons licenses per object;
  `scripts/setup_datasets.py --download-opa` records them.
- OPA-Pack class definitions and properties: arXiv:2505.13339 (the class property table in
  `data/annotations/opa_annotations.json` is transcribed from the paper).
- IR-BPP kitchen objects and pretrained weights: distributed by the IR-BPP authors.
