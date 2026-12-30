#!/bin/sh
# Nur für Entwickler: baut die Oberfläche neu (benötigt esbuild, react, react-dom).
cd "$(dirname "$0")" && esbuild src/main.tsx --bundle --minify --define:process.env.NODE_ENV='"production"' --legal-comments=eof --outfile=../wohnoptimizer/static/app.js
