from fastapi import FastAPI
from fastapi.responses import HTMLResponse

app = FastAPI(title="Lights Out")


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def home():
    return """
    <!DOCTYPE html>
    <html lang="en">
    <head>
      <meta charset="utf-8" />
      <meta name="viewport" content="width=device-width, initial-scale=1" />
      <title>Lights Out — Levels 1 to 10</title>
      <style>
        :root {
          --bg: #0f172a;
          --card: #1e293b;
          --text: #f8fafc;
          --muted: #94a3b8;
          --on: #facc15;
          --on-glow: rgba(250, 204, 21, 0.45);
          --off: #334155;
          --accent: #3b82f6;
          --accent-hover: #2563eb;
          --win: #22c55e;
        }
        * { box-sizing: border-box; }
        body {
          margin: 0;
          min-height: 100vh;
          display: grid;
          place-items: center;
          padding: 1.5rem;
          font-family: system-ui, -apple-system, sans-serif;
          background: var(--bg);
          color: var(--text);
        }
        .container {
          width: 100%;
          max-width: 520px;
          background: var(--card);
          border: 1px solid #334155;
          border-radius: 16px;
          padding: 1.5rem;
          box-shadow: 0 20px 40px rgba(0, 0, 0, 0.35);
        }
        .top-row {
          display: flex;
          justify-content: space-between;
          align-items: center;
          gap: 0.75rem;
          margin-bottom: 0.35rem;
        }
        h1 {
          margin: 0;
          font-size: 1.55rem;
        }
        select {
          background: #0f172a;
          color: var(--text);
          border: 1px solid #475569;
          border-radius: 8px;
          padding: 0.45rem 0.65rem;
          font-size: 0.9rem;
          cursor: pointer;
        }
        .subtitle {
          margin: 0 0 1.1rem;
          color: var(--muted);
          font-size: 0.92rem;
        }
        .stats {
          display: flex;
          justify-content: space-between;
          align-items: center;
          margin-bottom: 1rem;
          font-size: 0.92rem;
          color: var(--muted);
        }
        .stats strong {
          color: var(--text);
        }
        .grid {
          display: grid;
          gap: 7px;
          margin-bottom: 1.25rem;
        }
        .cell {
          aspect-ratio: 1 / 1;
          border: none;
          border-radius: 8px;
          cursor: pointer;
          transition: transform 0.08s ease, background-color 0.15s ease, box-shadow 0.15s ease;
        }
        .cell:active {
          transform: scale(0.94);
        }
        .cell.off {
          background: var(--off);
          box-shadow: inset 0 2px 4px rgba(0, 0, 0, 0.35);
        }
        .cell.on {
          background: var(--on);
          box-shadow: 0 0 12px var(--on-glow);
        }
        .controls {
          display: flex;
          gap: 10px;
        }
        button.action {
          flex: 1;
          padding: 0.7rem 0.9rem;
          font-size: 0.92rem;
          font-weight: 600;
          border-radius: 10px;
          border: none;
          cursor: pointer;
          color: white;
          background: var(--accent);
        }
        button.action:hover:not(:disabled) {
          background: var(--accent-hover);
        }
        button.action:disabled {
          opacity: 0.45;
          cursor: not-allowed;
        }
        button.secondary {
          background: #334155;
        }
        button.secondary:hover:not(:disabled) {
          background: #475569;
        }
        button.next-btn {
          background: #16a34a;
        }
        button.next-btn:hover:not(:disabled) {
          background: #15803d;
        }
        .banner {
          margin-top: 1rem;
          min-height: 1.4rem;
          text-align: center;
          font-weight: 600;
          color: var(--win);
        }
      </style>
    </head>
    <body>
      <main class="container">
        <div class="top-row">
          <h1>Lights Out</h1>
          <label for="levelSelect" class="subtitle" style="margin:0;">Level:</label>
          <select id="levelSelect" onchange="startLevel(Number(this.value))"></select>
        </div>
        <p id="gridInfo" class="subtitle"></p>

        <div class="stats">
          <div>Moves: <strong id="moves">0</strong></div>
          <div>Best (Level): <strong id="best">-</strong></div>
        </div>

        <div id="grid" class="grid" role="grid" aria-label="Lights Out board"></div>

        <div class="controls">
          <button class="action" type="button" onclick="startLevel(currentLevel)">New Puzzle</button>
          <button class="action secondary" type="button" onclick="restartPuzzle()">Restart</button>
          <button id="nextBtn" class="action next-btn" type="button" onclick="goToNextLevel()" disabled>Next Level</button>
        </div>

        <div id="banner" class="banner" aria-live="polite"></div>
      </main>

      <script>
        const STEPS_BY_LEVEL = {
          1: 1,
          2: 2,
          3: 4,
          4: 6,
          5: 8,
          6: 10,
          7: 12,
          8: 15,
          9: 18,
          10: 22
        };

        let currentLevel = 1;
        let board = [];
        let initialBoard = [];
        let moves = 0;
        let won = false;

        function getSize(level) {
          return level;
        }

        function populateLevelDropdown() {
          const select = document.getElementById("levelSelect");
          select.innerHTML = "";
          for (let lvl = 1; lvl <= 10; lvl++) {
            const size = getSize(lvl);
            const opt = document.createElement("option");
            opt.value = String(lvl);
            opt.textContent = `Level ${lvl} (${size}×${size})`;
            select.appendChild(opt);
          }
          select.value = String(currentLevel);
        }

        function createEmptyBoard(size) {
          return Array.from({ length: size }, () => Array(size).fill(false));
        }

        function cloneBoard(src) {
          return src.map(row => [...row]);
        }

        function toggleAt(target, r, c) {
          const size = target.length;
          const dirs = [
            [0, 0],
            [-1, 0],
            [1, 0],
            [0, -1],
            [0, 1]
          ];
          for (const [dr, dc] of dirs) {
            const nr = r + dr;
            const nc = c + dc;
            if (nr >= 0 && nr < size && nc >= 0 && nc < size) {
              target[nr][nc] = !target[nr][nc];
            }
          }
        }

        function isSolved(state) {
          return state.every(row => row.every(cell => !cell));
        }

        function updateBestDisplay() {
          const best = localStorage.getItem(`lights_out_best_lvl_${currentLevel}`);
          document.getElementById("best").textContent = best ? `${best}` : "-";
        }

        function startLevel(lvl) {
          currentLevel = Math.min(10, Math.max(1, lvl));
          document.getElementById("levelSelect").value = String(currentLevel);

          const size = getSize(currentLevel);
          const steps = STEPS_BY_LEVEL[currentLevel] || size * 2;
          document.getElementById("gridInfo").textContent =
            `Level ${currentLevel} of 10 • Square Grid: ${size}×${size}`;

          const next = createEmptyBoard(size);
          for (let i = 0; i < steps; i++) {
            const r = Math.floor(Math.random() * size);
            const c = Math.floor(Math.random() * size);
            toggleAt(next, r, c);
          }
          if (isSolved(next)) {
            toggleAt(next, 0, 0);
          }

          initialBoard = cloneBoard(next);
          board = cloneBoard(next);
          moves = 0;
          won = false;

          document.getElementById("nextBtn").disabled = true;
          document.getElementById("banner").textContent = "";
          render();
        }

        function restartPuzzle() {
          board = cloneBoard(initialBoard);
          moves = 0;
          won = false;
          document.getElementById("nextBtn").disabled = true;
          document.getElementById("banner").textContent = "";
          render();
        }

        function goToNextLevel() {
          if (currentLevel < 10) {
            startLevel(currentLevel + 1);
          }
        }

        function handleCellClick(r, c) {
          if (won) return;
          toggleAt(board, r, c);
          moves += 1;

          if (isSolved(board)) {
            won = true;
            const key = `lights_out_best_lvl_${currentLevel}`;
            const prevBest = Number(localStorage.getItem(key) || "0");
            if (!prevBest || moves < prevBest) {
              localStorage.setItem(key, String(moves));
            }

            if (currentLevel < 10) {
              document.getElementById("nextBtn").disabled = false;
              document.getElementById("banner").textContent =
                `Level ${currentLevel} solved in ${moves} moves! Click "Next Level".`;
            } else {
              document.getElementById("banner").textContent =
                `All 10 levels conquered! Final level solved in ${moves} moves.`;
            }
          }
          render();
        }

        function render() {
          const size = getSize(currentLevel);
          document.getElementById("moves").textContent = String(moves);
          updateBestDisplay();

          const gridEl = document.getElementById("grid");
          gridEl.style.gridTemplateColumns = `repeat(${size}, 1fr)`;
          gridEl.style.gap = size >= 8 ? "5px" : "8px";
          gridEl.innerHTML = "";

          for (let r = 0; r < size; r++) {
            for (let c = 0; c < size; c++) {
              const btn = document.createElement("button");
              const isOn = board[r][c];
              btn.type = "button";
              btn.className = `cell ${isOn ? "on" : "off"}`;
              btn.setAttribute("aria-label", `Row ${r + 1}, Column ${c + 1}, ${isOn ? "On" : "Off"}`);
              btn.setAttribute("aria-pressed", String(isOn));
              btn.addEventListener("click", () => handleCellClick(r, c));
              gridEl.appendChild(btn);
            }
          }
        }

        populateLevelDropdown();
        startLevel(1);
      </script>
    </body>
    </html>
    """