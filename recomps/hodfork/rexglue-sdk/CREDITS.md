# Credits (HoD fork of ReXGlue)

This is the HoD fork's copy of ReXGlue (upstream: github.com/rexglue/rexglue-sdk, BSD 3-Clause, see LICENSE).
Changes taken from other projects are listed here with their licence.

## Dojutsu/Harmony-of-Despair, branch `rexglue-sdk/windows-private-lan`

Source: https://github.com/Dojutsu/Harmony-of-Despair (branch tip badc1515 when reviewed, 2026-12-12). The branch is
a fork of ReXGlue under the same BSD 3-Clause licence; its LICENSE is identical to this repository's.

- `ee3f97c5` "Keep Linux clock frequency in nanosecond counter units": `src/base/clock_posix.cpp`.
- `21d556b5` "Bound BitStream copies and preserve partial-byte fields" (author Full-Send-Comp), the bounds guard
  only: `src/base/bit_stream.cpp`.

Licence of that code (the branch's LICENSE, reproduced in full):

```
Copyright (c) 2026, Tom Clay <tomc@tctechstuff.com>

Portions of this software are derived from the Xenia project:
Copyright (c) 2022, Ben Vanik and Xenia project contributors
https://xenia.jp

All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
   contributors may be used to endorse or promote products derived from
   this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## HarmonyRecomp (Wrexxial), BSD 3-Clause

Ports of HarmonyRecomp's SDK changes 16/21 (pad navigation in dialogs), 17 (pad remap hook), 20 (dialog retry),
27 (thunk safety net), 30 (window size is not a video mode) and 34 (key repeat), rewritten for v0.14. Change 24
(input queue) is replaced by the latched title read (`IInputSystem::GetTitleState`).

## AMD FidelityFX Super Resolution 1 (MIT), through Xenia (BSD 3-Clause)

The presenter's FSR 1 passes (`gpu.xenos.present_filter = "fsr1"`) use the compiled shaders
`src/gpu/xenos/host/shaders/{bytecode/d3d12_5_1,vulkan_spirv}/guest_output_ffx_fsr_{easu,rcas,rcas_dither}_ps.h`.
They were built by Xenia (github.com/xenia-project/xenia, BSD 3-Clause, Copyright (c) 2022 Ben Vanik and Xenia
contributors) from its `src/xenia/ui/shaders/guest_output_ffx_fsr_*.ps.xesl`, which include AMD's `ffx_a.h` and
`ffx_fsr1.h`, and were taken unchanged from upstream ReXGlue (commit a795de17^, removed upstream in a795de17); only
the array names changed. The multi pass flow in `presenter.{h,cpp}` and the D3D12 and Vulkan presenters follows
Xenia's presenter in the same commit.

```
Copyright (c) 2021 Advanced Micro Devices, Inc. All rights reserved.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
```
