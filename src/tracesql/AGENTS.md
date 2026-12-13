# Production package

- Keep static analysis deterministic and importable with the parser as its only external dependency.
- Bind conservatively. Distinguish aliases, scopes and catalog-unverified relation names. Expose missing coverage where dependent findings are suppressed.
- Keep SQL execution and observations outside static findings. Use the shared versioned report at adapter boundaries.
- Native diagnostics must run the original SQL unchanged on an immutable typed snapshot. Verify sibling results independently and name the population and comparator in the report.
