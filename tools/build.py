#!/usr/bin/env python3
"""Build a portable plugin, a standalone offline UI, and copyable instructions."""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "ai-fixpack"
DOCS = ROOT / "docs"
DIST = ROOT / "dist"


def zip_bytes(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, payload in sorted(files.items()):
            info = zipfile.ZipInfo(name, date_time=(2027, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, payload, compress_type=zipfile.ZIP_DEFLATED)
    return stream.getvalue()


def bundle():
    manifest = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
    html = (DOCS / "index.html").read_text(encoding="utf-8")
    catalog = json.loads(html.split('id="catalog">', 1)[1].split("</script>", 1)[0])
    if len(catalog) != 10 or len(set(r[0] for r in catalog)) != 10:
        raise ValueError("Expected 10 different skills")
    paths = ["plugin.json", "scripts/fixpack.py", "scripts/imagelock.mjs"]
    lite = {}
    for i, lang in enumerate(("en", "ru")):
        lite[lang] = "\n".join(row[2 + i][1] for row in catalog)
        if len(lite[lang]) > 1500:
            raise ValueError("Lite instructions exceed 1500 characters")
    for title, *_ in catalog:
        slug = re.sub(r"(?<=[a-z])(?=[A-Z])", "-", title).lower()
        path = f"skills/{slug}/SKILL.md"
        text = (PLUGIN / path).read_text(encoding="utf-8")
        if not text.startswith(f"---\nname: {slug}\n") or f"# {title}\n" not in text:
            raise ValueError(f"Incorrect skill metadata in {path}")
        paths.append(path)
    files = {path: (PLUGIN / path).read_bytes() for path in paths}
    files["LICENSE"] = (ROOT / "LICENSE").read_bytes()
    package = zip_bytes(files)
    version = manifest["version"]
    if f'v{version}' not in html:
        raise ValueError("Update the version shown on the Lite page")
    zip_name = f"AI-FixPack-{version}.zip"
    editor = (DOCS / "imagelock.html").read_text(encoding="utf-8")
    # Keep both tools in one file. Avoid external assets, data collection and fetch().
    html = html.replace('href="imagelock.html"', 'href="#imagelock"')
    html = html.replace("a.href='imagelock.html#'+lang", "a.href='#imagelock'")
    html = html.replace("<!-- plugin-download -->",
                        '<p><a id="bundle" download="' + zip_name +
                        '" href="data:application/zip;base64,' +
                        base64.b64encode(package).decode("ascii") + '">AI FixPack · ZIP</a></p>')
    html = html.replace("</body>", """
<dialog id="editor" style="border:0;border-radius:16px;background:#f7f7f2;width:96vw;height:94vh;height:94dvh;padding:0;max-width:1480px;overflow:hidden">
  <button id="close" style="height:46px;padding:0 20px;font-weight:650"></button>
  <iframe id="image" title="ImageLock" style="border:0;width:100%;height:calc(100% - 46px);display:block"></iframe>
</dialog>
<script>
const editorSource = """ + json.dumps(editor, ensure_ascii=False).replace("<", r"\u003c") + """;
const modal=byId('editor'), imageFrame=byId('image');
function syncLanguage(){imageFrame.contentDocument?.getElementById(lang)?.click()}
imageFrame.onload=syncLanguage;
byId('local').onclick=byId('imageLink').onclick=event=>{
 event.preventDefault();
 byId('close').textContent=lang==='ru'?'← Назад к настройкам':'← Back to instructions';
 modal.showModal();
 if(!imageFrame.hasAttribute('srcdoc'))imageFrame.srcdoc=editorSource;
 else syncLanguage();
};
byId('close').onclick=()=>modal.close();
</script>
</body>""")
    return {zip_name: package, "AI-FixPack.html": html.encode(),
            **{f"AI-FixPack-{lang}.txt": s.encode() for lang, s in lite.items()}}


if __name__ == "__main__":
    DIST.mkdir(exist_ok=True)
    for name, content in bundle().items():
        (DIST / name).write_bytes(content)
        print(f"{name}  {len(content):,} bytes")
