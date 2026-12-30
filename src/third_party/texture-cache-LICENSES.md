# Texture cache dependencies

Vendored unchanged from pinned upstream releases:

- LZ4 1.10.0: `lz4/lz4.c`, `lz4/lz4.h`, and for the room packer only
  `lz4/lz4hc.c`, `lz4/lz4hc.h`.
  https://github.com/lz4/lz4/tree/v1.10.0/lib
- xxHash 0.8.3: `xxhash/xxhash.h` (only XXH32 used).
  https://github.com/Cyan4973/xxHash/tree/v0.8.3

Both use the BSD 2-Clause license. Full copyright notices and license terms are
included at the beginning of the respective source/header files. Retain those
notices when redistributing source and provide these terms with binary bundles.
No system package, extra DLL or 64-bit library is required by this cache.
