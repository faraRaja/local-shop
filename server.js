// Local shop website. Run `node server.js`, then open http://localhost:3000
//
// Serves the pages in public/, starts the Python API (api.py), and passes
// /api requests through to it. Uses only built-in Node.js modules.
//
// Set API_HOST and API_PORT to use an API that is already running instead, as
// the Docker setup does.

const { spawn } = require("node:child_process");
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");

const PORT = Number(process.env.PORT) || 3000;
// 127.0.0.1 means only this computer can open the site.
const HOST = process.env.HOST || "127.0.0.1";
const API_HOST = process.env.API_HOST || "127.0.0.1";
const PYTHON = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");

const PAGES = {
  "/": ["index.html", "text/html; charset=utf-8"],
  "/app.js": ["app.js", "text/javascript; charset=utf-8"],
  "/style.css": ["style.css", "text/css; charset=utf-8"],
};

let apiPort = Number(process.env.API_PORT) || null;

function sendError(res, status, message) {
  if (res.headersSent) return res.destroy();
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify({ error: message }));
}

function passToApi(req, res) {
  const apiReq = http.request(
    { host: API_HOST, port: apiPort, method: req.method, path: req.url, headers: req.headers },
    (apiRes) => {
      res.writeHead(apiRes.statusCode, apiRes.headers);
      apiRes.pipe(res);
    }
  );
  apiReq.on("error", () => sendError(res, 502, "The Python API did not respond."));
  req.pipe(apiReq);
}

const server = http.createServer((req, res) => {
  if (req.url.startsWith("/api/")) return passToApi(req, res);

  const page = PAGES[req.url.split("?")[0]];
  if (!page || req.method !== "GET") return sendError(res, 404, "Not found.");
  const [file, type] = page;
  fs.readFile(path.join(__dirname, "public", file), (error, content) => {
    if (error) return sendError(res, 500, "Could not read the page.");
    res.writeHead(200, {
      "Content-Type": type,
      "Cache-Control": "no-cache",
      "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'",
      "X-Content-Type-Options": "nosniff",
    });
    res.end(content);
  });
});

server.on("error", (error) => {
  console.error(
    error.code === "EADDRINUSE"
      ? `Port ${PORT} is already in use. Try: PORT=${PORT + 1} node server.js`
      : error.message
  );
  process.exit(1);
});

function listen() {
  server.listen(PORT, HOST, () => {
    console.log(`Shop is running at http://localhost:${PORT}  (Ctrl+C to stop)`);
  });
}

function startApi() {
  // The API's stdin stays open while this process lives; when it closes, api.py stops.
  const api = spawn(PYTHON, ["api.py"], {
    cwd: __dirname,
    env: { ...process.env, PYTHONUNBUFFERED: "1" },
    stdio: ["pipe", "pipe", "inherit"],
  });

  let startup = "";
  api.stdout.on("data", (chunk) => {
    if (apiPort) return process.stdout.write(chunk); // e.g. password reset codes
    startup += chunk;
    const ready = startup.match(/API ready on port (\d+)\r?\n/);
    if (!ready) return;
    apiPort = Number(ready[1]);
    listen();
  });

  api.on("error", () => {
    console.error(`Could not start Python ("${PYTHON}"). Install Python 3, or set PYTHON to its path.`);
    process.exit(1);
  });
  api.on("exit", (code) => {
    console.error(`The Python API stopped (code ${code}).`);
    process.exit(1);
  });
}

process.on("SIGTERM", () => process.exit(0)); // `docker stop`

if (apiPort) listen();
else startApi();
