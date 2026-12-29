// pm2 start ecosystem.config.js
// PORT and JUSTDIAL_PROXY come from .env (config.py reads it).
const path = require("path");

module.exports = {
  apps: [{
    name: "justdial",
    cwd: __dirname,
    script: "run.py",
    interpreter: path.join(
      __dirname, "venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python"),
    env: { PYTHONUNBUFFERED: "1" },
  }],
};
