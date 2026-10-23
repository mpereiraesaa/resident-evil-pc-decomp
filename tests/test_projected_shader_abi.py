"""The runtime Wine VS and cached native PS must use the same varying slots.

Separate float2 UV and scalar depth fields were packed differently by those
compilers: the VS wrote o3.x, but the cached projected PS read v1.z. Keep them
one float3 semantic so the layout is unambiguous even across compilers.
"""
from pathlib import Path
import re
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]


def cached_shader(symbol):
    text = (ROOT / 'src/marni/ModernLightingBytecode.h').read_text()
    data = re.search(r'\b' + symbol + r'\[\] = \{(.*?)\};', text, re.S)
    if not data:
        raise ValueError('missing cached shader ' + symbol)
    return bytes(int(value) for value in data[1].split(',') if value.strip())


def signature(data, kind):
    if len(data) < 32 or data[:4] != b'DXBC':
        raise ValueError('not DXBC')
    size, chunks = struct.unpack_from('<II', data, 24)
    if size != len(data) or chunks > (len(data) - 32) // 4:
        raise ValueError('invalid DXBC container')
    for offset in struct.unpack_from('<' + 'I' * chunks, data, 32):
        if offset + 8 > len(data):
            raise ValueError('invalid DXBC chunk')
        length = struct.unpack_from('<I', data, offset + 4)[0]
        payload = data[offset + 8:offset + 8 + length]
        if len(payload) != length:
            raise ValueError('truncated DXBC chunk')
        if data[offset:offset + 4] != kind:
            continue
        if length < 8:
            raise ValueError('truncated signature')
        count = struct.unpack_from('<I', payload)[0]
        if count > (length - 8) // 24:
            raise ValueError('invalid signature count')
        result = {}
        for index in range(count):
            name, semantic, system, component, register, masks = struct.unpack_from(
                '<6I', payload, 8 + index * 24)
            end = payload.find(b'\0', name)
            if name >= length or end < 0:
                raise ValueError('invalid semantic name')
            result[(payload[name:end].decode('ascii').upper(), semantic)] = (
                register, masks & 255, component)
        return result
    raise ValueError('missing signature ' + repr(kind))


class ProjectedShaderAbiTests(unittest.TestCase):
    def test_cached_projected_pixel_shader_consumes_one_uv_depth_varying(self):
        inputs = signature(cached_shader('kModernProjectedPS'), b'ISGN')
        # Float32, register 1, xyz. The old cache split depth into TEXCOORD1.
        self.assertEqual(inputs[('TEXCOORD', 0)], (1, 7, 3))
        self.assertNotIn(('TEXCOORD', 1), inputs)
        self.assertEqual(inputs[('COLOR', 0)], (2, 15, 3))

    def test_runtime_vertex_and_legacy_pixel_interfaces_are_explicit(self):
        source = (ROOT / 'src/marni/MarniDX.cpp').read_text()
        for name in ('g_QuadVS_Source', 'g_Model3DVS_Source', 'g_QuadPS_Source'):
            shader = re.search(r'const char\* ' + name + r' = R"\((.*?)\)";', source, re.S)[1]
            self.assertRegex(shader, r'float3\s+texDepth\s*:\s*TEXCOORD0')
            self.assertNotIn('TEXCOORD1', shader)
        self.assertIn('o.texDepth = float3(input.tex, input.pos.z);', source)
        self.assertIn('o.texDepth = float3(input.tex, 0.0f);', source)
        self.assertIn('o.depth = i.texDepth.z;', source)

    def test_cached_projected_source_uses_the_same_uv_and_linear_depth(self):
        source = (ROOT / 'src/marni/ModernProjectedShader.h').read_text()
        self.assertRegex(source, r'float3\s+texDepth\s*:\s*TEXCOORD0')
        self.assertIn('float depth=i.texDepth.z;', source)
        self.assertIn('image.Sample(imageSampler,i.texDepth.xy)', source)


if __name__ == '__main__':
    unittest.main()
