// 실행: node serve.js  →  http://localhost:5500
const http = require("http")
const fs = require("fs")
const path = require("path")

const PORT = 5500
const FILES = {
  "/": ["index.html", "text/html; charset=utf-8"],
  "/index.html": ["index.html", "text/html; charset=utf-8"],
  "/data.json": ["data.json", "application/json; charset=utf-8"]
}

const server = http.createServer((req, res) => {
  const entry = FILES[req.url.split("?")[0]]
  if (!entry) {
    res.writeHead(404, { "content-type": "text/plain; charset=utf-8" })
    return res.end("Not found")
  }
  fs.readFile(path.join(__dirname, entry[0]), (error, body) => {
    if (error) {
      res.writeHead(500, { "content-type": "text/plain; charset=utf-8" })
      return res.end("Read error")
    }
    res.writeHead(200, { "content-type": entry[1], "cache-control": "no-store" })
    res.end(body)
  })
})

server.on("error", error => {
  console.error(error.code === "EADDRINUSE" ? PORT + "번 포트를 이미 사용 중입니다. 기존 서버를 종료하세요." : error.message)
  process.exit(1)
})

server.listen(PORT, "127.0.0.1", () => console.log("http://localhost:" + PORT))
