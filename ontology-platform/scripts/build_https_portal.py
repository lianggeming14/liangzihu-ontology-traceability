"""Build the hosted publication from the reviewed, versioned repository snapshot."""
from pathlib import Path
import json
import re
import shutil


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/fish/ontology-review"
SITE = ROOT / ".runtime/site-publish/api-center/dist"


def build():
    SITE.mkdir(parents=True, exist_ok=True)
    manifest_target = SITE.parent / ".openai/hosting.json"
    manifest_target.parent.mkdir(exist_ok=True)
    shutil.copyfile(ROOT / "infra/local-server/site-hosting.json", manifest_target)
    for name in ("index.html", "openapi.json", "guide.js", "guide.css"):
        shutil.copyfile(ROOT / "local_server/web/docs" / name, SITE / name)
    target = SITE / "snapshot"
    target.mkdir(exist_ok=True)
    for name in ("index.html", "assets.js", "assets.css", "model.mjs", "spatial-map.mjs",
                 "sphere-math.mjs", "ontology-sphere.mjs"):
        shutil.copyfile(SOURCE / name, target / name)
    manifest = json.loads((SOURCE / "data/manifest.json").read_text(encoding="utf-8"))
    # Only the public JSON navigation contract is included in the hosted build.
    wanted = {p.relative_to(SOURCE) for p in (SOURCE / "data").rglob("*") if p.is_file()
              and re.fullmatch(r"data/(?:(?:classes|details|relations)/[a-zA-Z0-9_/-]+\.json(?:\.gz)?|(?:manifest|map-features)\.json)", p.relative_to(SOURCE).as_posix())}
    for item in wanted:
        (target / item.parent).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SOURCE / item, target / item)
    for old in (target / "data").rglob("*"):
        if old.is_file() and old.relative_to(target) not in wanted:
            old.unlink()
    for concept in manifest["concepts"]:
        if concept.get("instances_path") and not (target / "data" / concept["instances_path"]).is_file():
            raise ValueError("Missing public class file")
    home = SITE / "index.html"
    intro = '<section><h2>浏览已发布的数据库快照</h2><p>{:,} 个实例，{} 个本体类型。可查看对象属性、双向关系和空间地图。数据版本以清单中的包摘要为准。</p><div class="actions"><a href="./snapshot/index.html">进入本体浏览器</a><a href="./snapshot/data/manifest.json">读取快照 JSON 清单</a></div><p>程序从 concepts 读取 instances_path，路径相对 snapshot/data/；.gz 分片解压后为 JSON。当前快照未含后续发布的关系球。下方 API 接口连接实际部署的数据服务。</p></section>'.format(manifest["counts"]["instances"], manifest["counts"]["classes"])
    home.write_text(home.read_text(encoding="utf-8").replace('<section id="start">', intro + '<section id="start">'), encoding="utf-8")
    print(f"Built {len(wanted)} public navigation assets")


if __name__ == "__main__":
    build()
