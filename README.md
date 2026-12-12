# Autotube (local)
Run once: `../.venv/bin/python run.py` -> runs/<id>/final.mp4 (topic -> script -> images -> voice -> ffmpeg).
Dashboard: `../.venv/bin/python dashboard/server.py` then open http://127.0.0.1:8800 (edit config, Generate, review, Approve & upload).
YouTube: create OAuth "Desktop" client in Google Cloud, save as client_secret.json, run `python run.py --auth`, then set upload_enabled / review_before_upload in config. Un-audited API projects upload as private.
Optional free keys (env): GROQ_API_KEY, GEMINI_API_KEY (faster scripts), PEXELS_API_KEY + image_source=pexels (HD stock instead of low-res AI).
Daily: schedule/com.autotube.daily.plist (copy to ~/Library/LaunchAgents and `launchctl load` when ready) or .github/workflows/daily.yml (not pushed).
