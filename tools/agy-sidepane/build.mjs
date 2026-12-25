import { build } from "esbuild";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "../..");
const OUT_FILE = path.join(REPO_ROOT, ".agents/plugins/gantry-sdd/ui/panel.html");
const MAX_BYTES = 2 * 1024 * 1024; // Well below AGY 10 MiB MCP App cap

function escapeInlineScript(code) {
  return code.replace(/<\/script/gi, "<\\/script");
}

function escapeInlineStyle(css) {
  return css.replace(/<\/style/gi, "<\\/style");
}

export async function buildSingleFileHtml() {
  const bundled = await build({
    entryPoints: [path.join(__dirname, "src/main.ts")],
    bundle: true,
    write: false,
    format: "iife",
    target: ["es2022"],
    minify: true,
    legalComments: "none",
  });

  if (!bundled.outputFiles?.length) {
    throw new Error("esbuild produced no output");
  }

  const jsCode = escapeInlineScript(bundled.outputFiles[0].text);
  const cssRaw = await readFile(path.join(__dirname, "src/styles.css"), "utf8");
  const cssCode = escapeInlineStyle(cssRaw);

  const html = `<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Gantry SDD</title>
<style>
${cssCode}
</style>
</head>
<body>
<div id="app" class="sdd-root" aria-live="polite"></div>
<script>
${jsCode}
</script>
</body>
</html>
`;

  // Offline CSP invariants: zero external script/stylesheet/font URLs
  const externalRef = /(?:src|href)\s*=\s*["']https?:\/\//i;
  if (externalRef.test(html)) {
    throw new Error("Offline CSP violation: detected external http(s) src/href in panel.html");
  }
  const bytes = Buffer.byteLength(html, "utf8");
  if (bytes > MAX_BYTES) {
    throw new Error(`panel.html exceeds size budget: ${bytes} bytes > ${MAX_BYTES}`);
  }

  await mkdir(path.dirname(OUT_FILE), { recursive: true });
  await writeFile(OUT_FILE, html, "utf8");
  console.log(`Built ${path.relative(REPO_ROOT, OUT_FILE)} (${(bytes / 1024).toFixed(1)} KiB)`);
}

buildSingleFileHtml().catch((err) => {
  console.error(err);
  process.exit(1);
});
