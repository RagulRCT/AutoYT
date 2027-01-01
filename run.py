import random, argparse, json, os, sys, time, traceback, datetime
from pipeline.util import ROOT, load_config, history, save_history, utc_now
from pipeline import templates, topics, script as scr, images, voice, edit, thumbnail

def prep(cfg, language, topic, hist=()):
    import random
    if sys.platform != "darwin": cfg["fonts"] = cfg.get("fonts_linux", cfg["fonts"])
    cfg["_category"] = topic["category"]; cfg["_lang"] = language; cfg["_font"] = cfg["fonts"].get(language, "Arial Black")
    v = cfg["voices"][language]; pool = v["kids"] if topic.get("kids") else v["pool"]
    last = [h.get("voice") for h in hist if h.get("voice")][-2:]
    cfg["_voice"] = random.choice([x for x in pool if x not in last] or pool)
    from pipeline.edit import CAP_STYLES, pick_look
    cfg["_look"] = pick_look(hist)
    if cfg.get("brand_fixed"):   # series identity: same voice, caption style and colour grade every episode; topic/template/footage/motion stay random
        cfg["_voice"] = pool[0]; g = cfg.get("brand_grade", "teal_orange"); cfg["_look"] = {**cfg["_look"], "grade": g, "label": g + "|" + cfg["_look"]["label"].split("|", 1)[-1]}
    lastc = [h.get("caption_style") for h in hist if h.get("caption_style")][-2:]
    if cfg.get("brand_fixed"): cfg["_cap"] = cfg.get("brand_cap", "boxed")
    else: cfg["_cap"] = random.choice([x for x in CAP_STYLES if x != "head" and x not in lastc] or [x for x in CAP_STYLES if x != "head"])
    st = cfg["visual_styles"][topic["visual_style"]]; cfg["image_style"] = st["prompt"]; cfg["_pix_kind"] = st.get("pixabay", "photo"); cfg["_vkind"] = st.get("video", "film")
    if not cfg.get("brand_fixed"):
        cfg["caption_highlight"] = random.choice(cfg.get("caption_palette", [cfg["caption_highlight"]]))
        cfg["voice_rate"] = random.choice(cfg.get("voice_rates", [cfg["voice_rate"]]))
    if cfg.get("_long"): cfg["voice_rate"] = cfg["long"]["voice_rate"]   # long-form commentary: 1.5x
    elif language == "Tamil" and cfg.get("tamil_voice_rate"): cfg["voice_rate"] = cfg["tamil_voice_rate"]   # Tamil sounds better at ~1.4x
    return cfg

def save_rec(hist, rec):
    for i, h in enumerate(hist):
        if h["run"] == rec["run"]: hist[i] = rec; break
    save_history(hist)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--auth", action="store_true"); ap.add_argument("--topic"); ap.add_argument("--upload-run")
    ap.add_argument("--language"); ap.add_argument("--category"); ap.add_argument("--slot"); ap.add_argument("--kind", choices=["short", "long"]); ap.add_argument("--no-upload", action="store_true"); ap.add_argument("--scheduled", action="store_true"); ap.add_argument("--print-refresh-token", action="store_true")
    a = ap.parse_args()
    if a.auth:
        from pipeline import upload; return upload.authorize()
    if a.print_refresh_token:
        from pipeline import upload; return print(upload.refresh_token())
    cfg = load_config(); hist = history()
    try:
        from pipeline import analytics; analytics.refresh(hist)
    except Exception as e: print("  analytics skipped:", str(e)[:100])
    if a.upload_run:
        from pipeline import upload
        rec = next(h for h in hist if h["run"] == a.upload_run); d = os.path.join(ROOT, "runs", a.upload_run)
        meta = json.load(open(os.path.join(d, "meta.json")))
        rec["youtube_id"] = upload.upload(cfg, meta["script"], os.path.join(d, "final.mp4"), os.path.join(d, "thumb.jpg"), rec.get("kids", False), rec.get("language", "English"), rec.get("kind") == "long")
        rec.update(status="uploaded", uploaded_at=utc_now(), error=None); save_rec(hist, rec); print("uploaded https://youtu.be/" + rec["youtube_id"]); return
    language = a.language or topics.weighted(cfg["language_weights"]); category = a.category
    is_long = (a.kind == "long") if a.kind else random.random() < cfg.get("long_weight", 0.5)
    if is_long:
        edit.set_size(1920, 1080, 24); thumbnail.W, thumbnail.H = 1280, 720; images.LAND = True; cfg["_long"] = True; category = a.category
        cfg["voice_rate"] = cfg["long"]["voice_rate"]; cfg["gemini_tts_tempo"] = cfg["long"]["gemini_tempo"]
    run = datetime.datetime.now().strftime("%Y%m%d-%H%M%S"); d = os.path.join(ROOT, "runs", run); os.makedirs(d)
    rec = {"run": run, "status": "running", "topic": None, "language": language, "category": category or "?", "slot": a.slot, "kind": "long" if is_long else "short", "started_at": utc_now()}
    hist.append(rec); save_history(hist)
    try:
        t0 = time.time(); print(f"[1/6] topic  (language={language}, category={category})")
        recent_t = [h.get("template") for h in hist[:-1] if h.get("template")][-4:]
        from pipeline import analytics
        cand = [k for k in templates.KINDS if k not in recent_t] or list(templates.KINDS)
        tkind = random.choices(cand, [analytics.weight(hist[:-1], k) for k in cand])[0] if (not is_long and random.random() < cfg.get("template_weight", 0.5)) else None
        try:
            from pipeline import analytics as _an
            cfg["_insights"] = _an.insights(hist[:-1]); w = _an.winner(hist[:-1]) if not is_long and not a.topic and random.random() < cfg.get("followup_chance", 0.25) else None
            if w: cfg["_followup"] = f"{w.get('title')} (topic: {w.get('topic')}, language {w.get('language')})"; rec["follow_of"] = w["run"]; print("  Part 2 of:", cfg["_followup"])
        except Exception as e: print("  learning skipped:", str(e)[:80])
        if is_long:
            try:
                from pipeline import trending; cfg["_trend"] = trending.growing(cfg); print("  trend:", (cfg["_trend"] or "none")[:160])
            except Exception as e: print("  trend skipped:", str(e)[:80])
        try:
            topic = (topics.manual_topic(cfg, hist[:-1], a.topic, category) if a.topic else topics.pick_long_topic(cfg, hist[:-1], language, category)) if is_long else topics.manual_topic(cfg, hist[:-1], a.topic, category) if a.topic else topics.pick_topic(cfg, hist[:-1], language, category, templates.KINDS[tkind] if tkind else None)
        except Exception as e:
            print('  topic LLM failed, using evergreen fallback topic:', str(e)[:100]); topic = topics.fallback_topic(cfg, hist[:-1], language); tkind = None
        tdata = None
        if tkind:
            try: tdata = templates.plan(tkind, topic); print("  template:", tkind, json.dumps(tdata)[:200])
            except Exception as e: print("  template plan failed, normal video:", e); tkind = None
        cfg = prep(cfg, language, topic, hist[:-1]); cfg["_ep"] = 0 if True else sum(1 for h in hist[:-1] if h.get("status") in ("uploaded", "ready", "upload_failed") and h.get("kind") != "long") + 1; rec["episode"] = cfg["_ep"] or None
        if is_long: topic["kids"] = False; cfg["_cap"] = cfg["long"]["cap"]
        category = topic["category"]
        rec.update(pillar=topic.get("pillar"), topic=topic["topic"], category=category, format=topic["format"], visual_style=topic["visual_style"], kids=topic["kids"], voice=cfg["_voice"], caption_style=cfg["_cap"], edit_style=cfg["_look"]["label"]); save_rec(hist, rec); print("  ->", topic)
        if tkind: cfg["_cap"] = "head"; rec["caption_style"] = "head"
        rec["template"] = tkind
        print("[2/6] script")
        for _try in range(2):
            try:
                s = scr.write_long_script(cfg, topic, language) if is_long else scr.write_script(cfg, topic, language, json.dumps(tdata) if tkind else None)
                s = scr.normalize(s, topic); break
            except Exception as e:
                print("  script attempt failed:", str(e)[:120])
                if _try: raise
                time.sleep(20)
        json.dump({"topic": topic, "script": s}, open(os.path.join(d, "meta.json"), "w"), indent=2, ensure_ascii=False)
        rec["title"] = s["title"]; save_rec(hist, rec)
        imgs = None
        if tkind: print("[3/6] template (no images needed)")
        else:
            print("[3/6] images"); imgs = images.make_images(cfg, s, d)
            if images.ATTR: s["description"] = (s.get("description") or "") + "\n\nPhoto credits: " + "; ".join(images.ATTR[:12])
        print("[4/6] voice"); wav, sc, total = voice.make_voice(cfg, s, d); print("  voice seconds", round(total, 1))
        if tkind:
            try:
                templates.render(tkind, tdata, [x["start"] for x in sc], total, d); imgs = [os.path.join(d, "tframe.jpg")]
            except Exception as e:
                print("  template render failed, falling back to images:", e); traceback.print_exc(); tkind = None; rec["template"] = None; cfg["_cap"] = "classic"
                if os.path.exists(os.path.join(d, "bg.mp4")): os.remove(os.path.join(d, "bg.mp4"))
                imgs = images.make_images(cfg, s, d)
        if cfg.get("cta"):
            try: templates.make_cta(d)
            except Exception as e: print("  cta skipped:", e)
        if is_long:   # chapters (first at 0:00, >=3, >=10s apart) + sources in the description
            ch, lastt = [], -99
            for x, sc_ in zip(s["scenes"], sc):
                if x.get("chapter") and sc_["start"] - lastt >= 10 or (not ch and x.get("chapter")):
                    t = int(sc_["start"] if ch else 0); ch.append(f"{t // 60}:{t % 60:02d} {x['chapter']}"); lastt = sc_["start"]
            if len(ch) >= 3: s["description"] += "\n\nChapters:\n" + "\n".join(ch)
            if s.get("sources"): s["description"] += "\n\nSources / further reading:\n- " + "\n- ".join(map(str, s["sources"][:6]))
            if total < cfg["long"]["min_sec"]: print(f"  WARNING: long video is only {total:.0f}s (< {cfg['long']['min_sec']}s)")
            json.dump({"topic": topic, "script": s}, open(os.path.join(d, "meta.json"), "w"), indent=2, ensure_ascii=False)
        print("[5/6] edit"); mp4 = edit.render(cfg, imgs, sc, total, wav, d, os.path.join(d, "final.mp4"))
        try: thumbnail.make(cfg, s, imgs, os.path.join(d, "thumb.jpg"), language)
        except Exception as e: print("  thumbnail failed, uploading without a custom one:", str(e)[:100])
        rec.update(status="ready", seconds=round(total, 1), render_sec=round(time.time() - t0)); save_rec(hist, rec)
        if cfg["upload_enabled"] and (cfg.get("auto_publish") or not cfg.get("review_before_upload")) and not a.no_upload:
            print("[6/6] upload"); from pipeline import upload
            for _u in range(3):
                try:
                    rec["youtube_id"] = upload.upload(cfg, s, mp4, os.path.join(d, "thumb.jpg"), topic["kids"], language, is_long)
                    rec.update(status="uploaded", uploaded_at=utc_now()); print("https://youtu.be/" + rec["youtube_id"])
                    if rec.get("follow_of"):
                        for h_ in hist:
                            if h_["run"] == rec["follow_of"]: h_["followed_up"] = True
                    if s.get("comment"):
                        try: upload.comment(rec["youtube_id"], s["comment"])
                        except Exception as e: print("  first comment skipped:", str(e)[:80])
                    break
                except Exception as e:
                    rec.update(status="upload_failed", error=str(e)[:300]); print("UPLOAD FAILED", _u + 1, e)
                    if "quota" in str(e).lower() or "403" in str(e) or "401" in str(e): break   # retrying won't help
                    time.sleep(30)
        else: print("[6/6] upload skipped")
        save_rec(hist, rec); print("DONE", mp4)
    except Exception as e:
        rec.update(status="failed", error=str(e)[:300]); save_rec(hist, rec); traceback.print_exc(); sys.exit(1)
main()
