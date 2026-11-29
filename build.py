"""Build the lean app: src/index.src.html (readable source, edit this) -> index.html (minified, what users load).
Run: python build.py   (needs Node; installs the minifier on first run)."""
import subprocess, os, sys, json
ROOT = os.path.dirname(os.path.abspath(__file__))
SRC, OUT = os.path.join(ROOT, "src", "index.src.html"), os.path.join(ROOT, "index.html")
TOOLS = os.path.join(ROOT, ".build")
BIN = os.path.join(TOOLS, "node_modules", ".bin", "html-minifier-terser")
if not os.path.exists(BIN):
    os.makedirs(TOOLS, exist_ok=True)
    subprocess.run(["npm", "i", "--prefix", TOOLS, "--no-save", "--silent", "html-minifier-terser@7"], check=True)
opts = ["--collapse-whitespace", "--conservative-collapse", "--remove-comments", "--minify-css",
        "--minify-js", json.dumps({"compress": {"passes": 2}, "mangle": True, "format": {"comments": False}})]
subprocess.run([BIN, *opts, "-o", OUT, SRC], check=True)
a, b = os.path.getsize(SRC), os.path.getsize(OUT)
print(f"index.html built: {a/1024:.0f} KB -> {b/1024:.0f} KB ({100-100*b/a:.0f}% smaller)")
