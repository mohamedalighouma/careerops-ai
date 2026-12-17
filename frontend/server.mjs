import {createServer} from "node:http";
import {readFile} from "node:fs/promises";
import {pathToFileURL} from "node:url";

const files = new Map([
  ["/", ["index.html","text/html"]],
  ["/app.js", ["dist/app.js","text/javascript"]],
  ["/style.css", ["style.css","text/css"]],
]);

export function server(container=false) {
  const api=container?"http://radar-api:8137":"http://127.0.0.1:8137";
  return createServer(async(req,res)=>{
    res.setHeader("Content-Security-Policy","default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; object-src 'none'");
    res.setHeader("X-Content-Type-Options","nosniff");
    res.setHeader("Referrer-Policy","no-referrer");
    res.setHeader("Cache-Control","no-store");
    if(!/^(localhost|127\.0\.0\.1)(:\d+)?$/.test(req.headers.host||"")) return res.writeHead(403).end();
    try {
      if(req.method==="GET" && files.has(req.url)){
        const [file,type]=files.get(req.url);
        const data=await readFile(new URL(file,import.meta.url));
        return res.writeHead(200,{"Content-Type":type+"; charset=utf-8"}).end(data);
      }
      if(req.method!=="POST"||req.url!=="/api/radar")return res.writeHead(404).end();
      if(req.headers.origin!=="http://"+req.headers.host || req.headers["content-type"]!=="application/json")return res.writeHead(403).end();
      const chunks=[];
      let bytes=0;
      for await(const chunk of req){
        bytes+=chunk.length;
        if(bytes>4096)return res.writeHead(413).end();
        chunks.push(chunk);
      }
      const result=await fetch(api+"/api/radar",{method:"POST",headers:{"Content-Type":"application/json","X-Fixture":"radar-v1"},body:Buffer.concat(chunks),signal:AbortSignal.timeout(10000),redirect:"error"});
      if(!result.ok)return res.writeHead(result.status).end();
      const data=await result.text();
      res.writeHead(200,{"Content-Type":"application/json"}).end(data);
    } catch {res.writeHead(503).end();}
  });
}
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
  const container=process.argv.includes("--container");
  server(container).listen(4173,container?"0.0.0.0":"127.0.0.1");
}
