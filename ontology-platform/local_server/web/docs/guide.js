"use strict";
const el = id => document.getElementById(id);
if (location.pathname.startsWith("/docs/")) el("base").value = location.origin;
function visit(path) {
  try {
    const url = new URL(el("base").value);
    const local = ["127.0.0.1","localhost","[::1]"].includes(url.hostname);
    if ((url.protocol !== "https:" && !(local && url.protocol === "http:")) || url.username || url.password || url.pathname !== "/" || url.search || url.hash) throw Error();
    window.open(new URL(path,url.origin).href, "_blank", "noopener,noreferrer");
    el("feedback").textContent = "";
  } catch { el("feedback").textContent = "请填写 HTTPS 服务根地址。本机可使用 http://127.0.0.1:8792。"; }
}
el("launch").onclick = () => visit("/");
el("ready").onclick = () => visit("/ready");
fetch("./openapi.json").then(r => {if(!r.ok) throw Error(); return r.json()}).then(spec => {
  function render() {
    const list=el("entries"); list.replaceChildren();
    const term=el("filter").value.trim().toLowerCase();
    let group="";
    for(const [path, methods] of Object.entries(spec.paths)){
      for(const [method, op] of Object.entries(methods)){
        const title=method.toUpperCase()+" "+path+" · "+op.summary;
        if(!(title+" "+op.tags[0]+" "+op.description).toLowerCase().includes(term)) continue;
        if(group!==op.tags[0]){group=op.tags[0];const h=document.createElement("h3");h.textContent=group;list.append(h)}
        const d=document.createElement("details"),s=document.createElement("summary"),p=document.createElement("p"),args=document.createElement("p");
        s.textContent=title;p.textContent=op.description;
        args.textContent="参数 "+(op.parameters.map(v=>v.name+(v.required?"（必填）":"")).join("、")||"无");
        d.append(s,p,args);list.append(d);
      }
    }
    if(!list.childElementCount) list.textContent="没有匹配的接口。";
  }
  el("filter").addEventListener("input",render);render();
}).catch(()=>{el("entries").textContent="接口契约加载失败，请刷新或下载 OpenAPI。"});
