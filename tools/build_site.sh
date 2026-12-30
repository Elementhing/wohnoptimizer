#!/bin/sh
# Baut die statische Browser-Version nach ./site (für GitHub Pages).
# Benötigt: esbuild, react, react-dom (siehe ui/build.sh) und das npm-Paket pyodide@0.26.4 (PYODIDE_DIR).
set -e
cd "$(dirname "$0")/.."
PYODIDE_DIR="${PYODIDE_DIR:-/root/pyo/node_modules/pyodide}"
rm -rf site && mkdir -p site/pyodide
esbuild ui/src/main.tsx --bundle --minify --define:process.env.NODE_ENV='"production"' --legal-comments=eof --outfile=site/app.js
cp wohnoptimizer/static/app.css site/
for f in pyodide.js pyodide.asm.js pyodide.asm.wasm python_stdlib.zip pyodide-lock.json; do cp "$PYODIDE_DIR/$f" site/pyodide/; done
cp tools/worker.js site/worker.js
python3 - <<'PY'
import zipfile, pathlib
root = pathlib.Path("wohnoptimizer")
with zipfile.ZipFile("site/engine.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(root.rglob("*.py")):
        if "static" in f.parts or "__pycache__" in f.parts or f.name == "server.py": continue
        z.write(f, f.as_posix())
PY
cat > site/index.html <<'HTML'
<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>WohnOptimizer</title><link rel="stylesheet" href="app.css">
<style>#boot{position:fixed;bottom:12px;right:12px;background:#222;color:#fff;padding:8px 14px;border-radius:6px;font:14px sans-serif;z-index:99}</style></head>
<body><div id="root"></div><div id="boot">Rechenkern wird geladen …</div><script>window.STATIC=true;window.TOKEN=""</script><script src="app.js"></script></body></html>
HTML
touch site/.nojekyll
du -sh site
