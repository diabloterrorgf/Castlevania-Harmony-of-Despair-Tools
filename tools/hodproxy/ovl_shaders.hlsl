// ovl_shaders.hlsl: the proxy overlay layer's quad shaders (ovl_d3d12.h, 2026-12-12). Compiled by make_ovl_shaders.cmd
// with the Windows SDK's fxc into ovl_shaders.h (committed: the proxy build needs no shader compiler).
// A vertex: its back buffer pixel (x, y), its place in the glyph atlas (u, v; a solid quad points at the atlas's
// white texels), ring (1: the glyph's outline drawn black under it; 0: none) and its colour (RGBA8, straight alpha).
// The atlas is R8G8: R the letter's coverage, G its outline's.
#define RS "RootFlags(ALLOW_INPUT_ASSEMBLER_INPUT_LAYOUT), RootConstants(num32BitConstants=4, b0), " \
           "DescriptorTable(SRV(t0), visibility=SHADER_VISIBILITY_PIXEL), " \
           "StaticSampler(s0, filter=FILTER_MIN_MAG_MIP_POINT, addressU=TEXTURE_ADDRESS_CLAMP, " \
           "addressV=TEXTURE_ADDRESS_CLAMP, visibility=SHADER_VISIBILITY_PIXEL)"

cbuffer K : register(b0) {
  float2 g_inv;   // 2 / back buffer width, 2 / height
  float2 g_pad;
};
Texture2D<float2> g_atlas : register(t0);
SamplerState g_pt : register(s0);

struct VIn {
  float2 pos : POSITION;
  float2 uv : TEXCOORD0;
  float ring : TEXCOORD1;
  float4 col : COLOR0;
};
struct VOut {
  float4 pos : SV_Position;
  float2 uv : TEXCOORD0;
  float ring : TEXCOORD1;
  float4 col : COLOR0;
};

[RootSignature(RS)]
VOut vs_main(VIn v) {
  VOut o;
  o.pos = float4(v.pos.x * g_inv.x - 1.0, 1.0 - v.pos.y * g_inv.y, 0.0, 1.0);
  o.uv = v.uv;
  o.ring = v.ring;
  o.col = v.col;
  return o;
}

[RootSignature(RS)]
float4 ps_main(VOut i) : SV_Target {
  float2 c = g_atlas.Sample(g_pt, i.uv);
  float a = max(c.x, c.y * i.ring);   // (the letter over its black ring: colour times the letter's coverage)
  if (a <= 0.0) discard;
  return float4(i.col.rgb * (c.x / a), a * i.col.a);
}
