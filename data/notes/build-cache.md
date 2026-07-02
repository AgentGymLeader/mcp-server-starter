# Build Cache Notes

A small build cache can keep fingerprints for source files and generated assets.
The cache should store enough context to explain why an entry was reused, such
as the tool version, input hash, and output path. A plain JSON index is usually
enough for a starter project.
