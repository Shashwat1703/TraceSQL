# Production package

- Keep static analysis deterministic and importable with the parser as its only external dependency.
- Bind conservatively. Distinguish aliases, scopes and catalog-unverified relation names. Expose missing coverage where dependent findings are suppressed.
- Keep SQL execution and observations outside static findings. Use the shared versioned report at adapter boundaries.
