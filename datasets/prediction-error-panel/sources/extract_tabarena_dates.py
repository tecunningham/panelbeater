import ast, sys, json, pathlib
root = pathlib.Path(sys.argv[1])
FIELDS = ("date_introduced", "organization", "reference_url", "leakage_evidence", "display_name", "commercial_use", "name")
out = {}
def const(n):
    return n.value if isinstance(n, ast.Constant) else None
for f in sorted(root.rglob("*.py")):
    try: tree = ast.parse(f.read_text())
    except Exception: continue
    desc, dicts, maps = {}, {}, {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name, v = node.targets[0].id, node.value
            if isinstance(v, ast.Dict):
                d = {const(k): const(val) for k, val in zip(v.keys, v.values) if k is not None and const(k) is not None}
                maps[name] = d
                dicts[name] = d
            if isinstance(v, ast.Call):
                kw = {k.arg: const(k.value) for k in v.keywords if k.arg}
                spreads = [k.value.id for k in v.keywords if k.arg is None and isinstance(k.value, ast.Name)]
                fn = v.func
                fname = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
                if fname == "dict":
                    for s in spreads: kw = {**dicts.get(s, {}), **kw}
                    dicts[name] = kw
                elif fname == "ModelDescriptor":
                    desc[name] = kw
    # second pass in source order for method_metadata / MethodMetadata calls
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call): continue
        fn = node.func
        kw = {k.arg: const(k.value) for k in node.keywords if k.arg}
        spreads = [k.value.id for k in node.keywords if k.arg is None and isinstance(k.value, ast.Name)]
        base = {}
        for s in spreads: base.update(dicts.get(s, {}))
        if isinstance(fn, ast.Attribute) and fn.attr == "method_metadata" and isinstance(fn.value, ast.Name):
            base = {**desc.get(fn.value.id, {}), **base}
        elif not (isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name) and fn.value.id == "MethodMetadata") and getattr(fn, "id", "") != "MethodMetadata":
            continue
        kw = {**base, **{k: v for k, v in kw.items() if v is not None}}
        m = kw.get("method")
        if m:
            rec = {k: kw.get(k) for k in FIELDS}
            rec["file"] = str(f.relative_to(root))
            out.setdefault(m, rec)
    for mapname, field in (("methods_to_date_introduced_map", "date_introduced"), ("methods_to_organization_map", "organization"), ("methods_to_url_map", "reference_url")):
        for m, v in maps.get(mapname, {}).items():
            out.setdefault(m, {"file": str(f.relative_to(root))})[field] = v
json.dump(out, sys.stdout, indent=1, sort_keys=True)
