# Ultron desktop integration

Source: https://github.com/SAGAR-TAMANG/ultron-by-sagar-builds
Upstream revision: `a65306f5a9568655551ec27445f773f20273223a`.

Copyright 2026 Sagar Tamang. Original MIT license is retained in LICENSE.

The upstream Three.js orb and optional MediaPipe gestures are embedded into the Python Qt desktop assistant via PyQt6-WebEngine. Local changes add a static Next.js export, live assistant status, and speaking-responsive exposure. Camera access is optional and prompts when enabled. Gesture model/wasm downloads need internet access.

Build with `npm ci` and `npm run build` in this folder, or run the project setup.py. Launch `python main.py` from the project root. The exported assets are served only on a dynamically assigned loopback port; API keys, contacts, and Python source are never served. The existing Python backend still handles all commands. F10 toggles core view; F11 toggles fullscreen. If WebEngine or built assets are unavailable, the native amber core is used.

The frontend source and lockfile are committed; generated node_modules, .next, and out folders are not. Rebuild after pulling UI updates.
