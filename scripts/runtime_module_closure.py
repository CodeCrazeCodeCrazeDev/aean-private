"""Static import closure of the mandatory test surface — the required
runtime modules for the restricted operating profile."""
import ast
import os

LOCAL_ROOTS = ("ops", "aean", "cockpit", "scripts")


def _exists_exact(path):
    """Case-sensitive existence — Windows os.path.isfile is case-insensitive
    and would fabricate phantom modules from class names (ops.Venture
    resolving to ops/venture.py, which then fails import)."""
    parent, name = os.path.split(path)
    try:
        return name in os.listdir(parent or ".")
    except OSError:
        return False


def _module_file(modname):
    parts = modname.split(".")
    if parts[0] not in LOCAL_ROOTS:
        return None
    path = os.path.join(*parts) + ".py"
    if _exists_exact(path):
        return path
    init = os.path.join(*parts, "__init__.py")
    return init if _exists_exact(init) else None


def _imports_of(path):
    try:
        tree = ast.parse(open(path, encoding="utf-8").read())
    except Exception:
        return set()
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                out.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            out.add(node.module)
            # `from scripts import gate_a_status` imports the submodule, not
            # just the package — emit the candidate submodule path as well;
            # unresolvable names are dropped by _module_file
            for alias in node.names:
                out.add(f"{node.module}.{alias.name}")
    return out


def closure(seed_files):
    seen, queue = set(), list(seed_files)
    for f in seed_files:
        seen.add(f)
    modules = set()
    while queue:
        path = queue.pop()
        for mod in _imports_of(path):
            for candidate in (mod, mod.rsplit(".", 1)[0] if "." in mod else mod):
                f = _module_file(candidate)
                if f and f not in seen:
                    seen.add(f)
                    modules.add(f)
                    queue.append(f)
                    break
    return sorted(m.replace("\\", "/") for m in modules)
