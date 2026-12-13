import argparse, json, os, sys, time, traceback, datetime
from pipeline.util import ROOT, load_config, history, save_history, utc_now
from pipeline import topics, script as scr, images, voice, edit, thumbnail

def prep(cfg, language, topic, hist=()):
    import random
    if sys.platform != "darwin": cfg["fonts"] = cfg.get("fonts_linux", cfg["fonts"])
    cfg["_category"] = topic["category"]; cfg["_lang"] = language; cfg["_font"] = cfg["fonts"].get(language, "Arial Black")
    v = cfg["voices"][language]; pool = v["kids"] if topic.get("kids") else v["pool"]
    last = [h.get("voice") for h in hist if h.get("voice")][-2:]
    cfg["_voice"] = random.choice([x for x in pool if x not in last] or pool)
    from pipeline.edit import CAP_STYLES, pick_look
    cfg["_look"] = pick_look(hist)
    lastc = [h.get("caption_style") for h in hist if h.get("caption_style")][-2:]
    cfg["_cap"] = random.choice([x for x in CAP_STYLES if x not in lastc] or list(CAP_STYLES))
    st = cfg["visual_styles"][topic["visual_style"]]; cfg["image_style"] = st["prompt"]; cfg["_pix_kind"] = st.get("pixabay", "photo"); cfg["_vkind"] = st.get("video", "film")
    cfg["caption_highlight"] = random.choice(cfg.get("caption_palette", [cfg["caption_highlight"]]))
    cfg["voice_rate"] = random.choice(cfg.get("voice_rates", [cfg["voice_rate"]]))
    return cfg

def save_rec(hist, rec):
    for i, h in enumerate(hist):
        if h["run"] == rec["run"]: hist[i] = rec; break
    save_history(hist)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--auth", action="store_true"); ap.add_argument("--topic"); ap.add_argument("--upload-run")
    ap.add_argument("--language"); ap.add_argument("--category"); ap.add_argument("--slot"); ap.add_argument("--no-upload", action="store_true"); ap.add_argument("--scheduled", action="store_true"); ap.add_argument("--print-refresh-token", action="store_true")
    a = ap.parse_args()
    if a.auth:
        from pipeline import upload; return upload.authorize()
    if a.print_refresh_token:
        from pipeline import upload; return print(upload.refresh_token())
    cfg = load_config(); hist = history()
    if a.scheduled:  # cloud cron: respect the daily YouTube quota (resets midnight Pacific)
        from pipeline.util import pt_date
        n = sum(1 for h in hist if h.get("status") == "uploaded" and h.get("uploaded_at") and pt_date(h["uploaded_at"]) == pt_date())
        if cfg.get("daily_upload_limit", 0) and n >= cfg["daily_upload_limit"]: print(f"quota reached ({n}), skipping"); return
        # catch-up: cron fires often; post only if an IST slot is due (within catchup_minutes) and not yet filled
        ist = datetime.datetime.utcnow() + datetime.timedelta(hours=5, minutes=30); due = None
        for t in sorted(cfg["schedule_times"]):
            hh, mm = map(int, t.split(":")); st_ = ist.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if 0 <= (ist - st_).total_seconds() <= cfg.get("catchup_minutes", 100) * 60: due = f"{st_.date()}|{t}"
        if not due: print("no slot due, skipping"); return
        if any(h.get("slot") == due and h.get("status") in ("running", "ready", "uploaded", "upload_failed") for h in hist): print(f"slot {due} already done, skipping"); return
        a.slot = due; print("slot", due)
    if a.upload_run:
        from pipeline import upload
        rec = next(h for h in hist if h["run"] == a.upload_run); d = os.path.join(ROOT, "runs", a.upload_run)
        meta = json.load(open(os.path.join(d, "meta.json")))
        rec["youtube_id"] = upload.upload(cfg, meta["script"], os.path.join(d, "final.mp4"), os.path.join(d, "thumb.jpg"), rec.get("kids", False), rec.get("language", "English"))
        rec.update(status="uploaded", uploaded_at=utc_now(), error=None); save_rec(hist, rec); print("uploaded https://youtu.be/" + rec["youtube_id"]); return
    language = a.language or topics.weighted(cfg["language_weights"]); category = a.category
    run = datetime.datetime.now().strftime("%Y%m%d-%H%M%S"); d = os.path.join(ROOT, "runs", run); os.makedirs(d)
    rec = {"run": run, "status": "running", "topic": None, "language": language, "category": category or "?", "slot": a.slot, "started_at": utc_now()}
    hist.append(rec); save_history(hist)
    try:
        t0 = time.time(); print(f"[1/6] topic  (language={language}, category={category})")
        topic = topics.manual_topic(cfg, hist[:-1], a.topic, category) if a.topic else topics.pick_topic(cfg, hist[:-1], language, category)
        cfg = prep(cfg, language, topic, hist[:-1]); category = topic["category"]
        rec.update(topic=topic["topic"], category=category, format=topic["format"], visual_style=topic["visual_style"], kids=topic["kids"], voice=cfg["_voice"], caption_style=cfg["_cap"], edit_style=cfg["_look"]["label"]); save_rec(hist, rec); print("  ->", topic)
        print("[2/6] script"); s = scr.write_script(cfg, topic, language)
        json.dump({"topic": topic, "script": s}, open(os.path.join(d, "meta.json"), "w"), indent=2, ensure_ascii=False)
        rec["title"] = s["title"]; save_rec(hist, rec)
        print("[3/6] images"); imgs = images.make_images(cfg, s, d)
        print("[4/6] voice"); wav, sc, total = voice.make_voice(cfg, s, d); print("  voice seconds", round(total, 1))
        print("[5/6] edit"); mp4 = edit.render(cfg, imgs, sc, total, wav, d, os.path.join(d, "final.mp4"))
        thumbnail.make(cfg, s, imgs, os.path.join(d, "thumb.jpg"), language)
        rec.update(status="ready", seconds=round(total, 1), render_sec=round(time.time() - t0)); save_rec(hist, rec)
        if cfg["upload_enabled"] and (cfg.get("auto_publish") or not cfg.get("review_before_upload")) and not a.no_upload:
            print("[6/6] upload"); from pipeline import upload
            try:
                rec["youtube_id"] = upload.upload(cfg, s, mp4, os.path.join(d, "thumb.jpg"), topic["kids"], language)
                rec.update(status="uploaded", uploaded_at=utc_now()); print("https://youtu.be/" + rec["youtube_id"])
            except Exception as e:
                rec.update(status="upload_failed", error=str(e)); print("UPLOAD FAILED", e)
        else: print("[6/6] upload skipped")
        save_rec(hist, rec); print("DONE", mp4)
    except Exception as e:
        rec.update(status="failed", error=str(e)[:300]); save_rec(hist, rec); traceback.print_exc(); sys.exit(1)
main()
