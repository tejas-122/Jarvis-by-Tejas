import subprocess
import sys

print("Installing requirements...")
subprocess.run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], check=True)

print("Installing Playwright browsers...")
subprocess.run([sys.executable, "-m", "playwright", "install"], check=True)




# Build the embedded Ultron UI after installing Python dependencies.
from pathlib import Path
import shutil
npm = shutil.which("npm")
frontend = Path(__file__).resolve().parent / "ultron_ui"
if npm and frontend.exists():
    subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=frontend, check=True)
    subprocess.run([npm, "run", "build"], cwd=frontend, check=True)
else:
    print("Install Node.js/npm and run npm ci && npm run build inside ultron_ui for the 3D orb. Native core remains available.")

print("Setup complete. Run python main.py to start Ultron.")
