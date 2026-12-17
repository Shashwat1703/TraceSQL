export function investigationRevision() {
  let revision = 0;
  let active = null;
  return {
    get value() { return revision; },
    get active() { return active; },
    invalidate() { revision++; active = null; },
    begin(kind) {
      active = { revision, kind };
      return active;
    },
    current(request) { return active === request && request.revision === revision; },
    finish(request) { if (active === request) active = null; },
    stale(result) { return Boolean(result && result.revision !== revision); },
  };
}
