#include <cstdio>
#include <d3dcompiler.h>
#include <fstream>
#include <string>
int main(int n, char **v)
{
    int fail = 0;
    for (int i = 1; i + 2 < n; i += 3)
    {
        std::ifstream in(v[i]);
        std::string s((std::istreambuf_iterator<char>(in)), {});
        ID3DBlob *b = 0, *e = 0;
        HRESULT hr = D3DCompile(s.data(), s.size(), v[i], 0, 0, v[i + 1], v[i + 2],
                                D3DCOMPILE_ENABLE_STRICTNESS, 0, &b, &e);
        printf("%s %08lx\n", v[i], (unsigned long)hr);
        if (e)
        {
            puts((char *)e->GetBufferPointer());
            e->Release();
        }
        if (b)
        {
            std::ofstream out(std::string(v[i]) + ".cso", std::ios::binary);
            out.write((const char *)b->GetBufferPointer(), b->GetBufferSize());
            b->Release();
        }
        if (FAILED(hr))
            ++fail;
    }
    return fail;
}
