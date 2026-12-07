import os, sqlite3, subprocess, threading, time
from pathlib import Path
from datetime import datetime, timezone, timedelta
import cv2
from fastapi import FastAPI, Header, HTTPException, Depends, Query
from fastapi.responses import FileResponse

CAMS=[f"cam{i:02d}" for i in range(1,6)]
RTSP=os.getenv("RTSP_BASE","rtsp://mediamtx:8554")
ROOT=Path(os.getenv("DATA_ROOT","/data")).resolve()
REC=ROOT/"recordings"; EVT=ROOT/"events"; DB=ROOT/"recordings.sqlite3"
KEY=os.getenv("RECORDER_API_KEY",""); RET=int(os.getenv("RETENTION_DAYS","30"))
SEG=int(os.getenv("SEGMENT_SECONDS","300")); RATE=os.getenv("RECORDING_BITRATE","512k")
STOP=threading.Event(); PROCS={}; THREADS=[]; LOCK=threading.Lock()
app=FastAPI(title="Local CCTV Recorder",version="1.0.0")

def conn():
    DB.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB,timeout=30); c.row_factory=sqlite3.Row; return c

def init_db():
    with conn() as c:
        c.execute("CREATE TABLE IF NOT EXISTS recordings(id INTEGER PRIMARY KEY,camera_id TEXT,started_at TEXT,path TEXT UNIQUE,size_bytes INTEGER)")
        c.execute("CREATE TABLE IF NOT EXISTS motion_events(id INTEGER PRIMARY KEY,camera_id TEXT,occurred_at TEXT,snapshot TEXT,motion_pixels INTEGER)")
        c.execute("CREATE INDEX IF NOT EXISTS rec_idx ON recordings(camera_id,started_at)")
        c.execute("CREATE INDEX IF NOT EXISTS evt_idx ON motion_events(camera_id,occurred_at)")

def auth(x_recorder_key:str=Header(default="")):
    if not KEY: raise HTTPException(503,"Set RECORDER_API_KEY in .env")
    if x_recorder_key != KEY: raise HTTPException(401,"Invalid recorder API key")

def ffmpeg_cmd(cam):
    folder=REC/cam; folder.mkdir(parents=True,exist_ok=True)
    return ["ffmpeg","-hide_banner","-loglevel","warning","-rtsp_transport","tcp","-i",f"{RTSP}/{cam}","-an",
      "-vf","scale=854:480:force_original_aspect_ratio=decrease,pad=854:480:(ow-iw)/2:(oh-ih)/2,fps=15",
      "-c:v","libx264","-preset","ultrafast","-tune","zerolatency","-pix_fmt","yuv420p",
      "-b:v",RATE,"-maxrate",RATE,"-bufsize","1024k","-g","30","-f","segment","-segment_time",str(SEG),
      "-reset_timestamps","1","-strftime","1",str(folder/"%Y%m%dT%H%M%S.mp4")]

def index_files():
    for cam in CAMS:
        for p in (REC/cam).glob("*.mp4"):
            try:
                st=p.stat()
                # Do not index the currently-written segment; MP4 is finalized when FFmpeg rolls to the next segment.
                if time.time() - st.st_mtime < 15:
                    continue
                stamp=datetime.fromtimestamp(st.st_mtime,timezone.utc).isoformat()
                with LOCK,conn() as c: c.execute("INSERT OR IGNORE INTO recordings(camera_id,started_at,path,size_bytes) VALUES(?,?,?,?)",(cam,stamp,str(p.resolve()),st.st_size))
            except FileNotFoundError: pass

def recorder_loop(cam):
    while not STOP.is_set():
        p=subprocess.Popen(ffmpeg_cmd(cam),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); PROCS[cam]=p
        while p.poll() is None and not STOP.wait(2): pass
        if p.poll() is None: p.terminate()
        STOP.wait(3)

def motion_loop(cam):
    last=0; bg=cv2.createBackgroundSubtractorMOG2(history=250,varThreshold=32,detectShadows=True)
    while not STOP.is_set():
        cap=cv2.VideoCapture(f"{RTSP}/{cam}",cv2.CAP_FFMPEG)
        if not cap.isOpened(): cap.release(); STOP.wait(3); continue
        n=0
        while not STOP.is_set():
            ok,frame=cap.read()
            if not ok: break
            n+=1
            if n%3: continue
            mask=bg.apply(cv2.resize(frame,(320,180))); _,mask=cv2.threshold(mask,240,255,cv2.THRESH_BINARY)
            pixels=int(cv2.countNonZero(mask)); now=time.time()
            if pixels>1200 and now-last>30:
                dt=datetime.now(timezone.utc); folder=EVT/cam/dt.strftime("%Y/%m/%d"); folder.mkdir(parents=True,exist_ok=True)
                snap=folder/(dt.strftime("%H%M%S")+".jpg"); cv2.imwrite(str(snap),frame,[int(cv2.IMWRITE_JPEG_QUALITY),75])
                with LOCK,conn() as c: c.execute("INSERT INTO motion_events(camera_id,occurred_at,snapshot,motion_pixels) VALUES(?,?,?,?)",(cam,dt.isoformat(),str(snap.resolve()),pixels))
                last=now
        cap.release(); STOP.wait(2)

def retention_loop():
    while not STOP.wait(3600):
        cutoff=(datetime.now(timezone.utc)-timedelta(days=RET)).isoformat()
        with LOCK,conn() as c:
            for r in c.execute("SELECT id,path FROM recordings WHERE started_at<?",(cutoff,)).fetchall():
                p=Path(r["path"]).resolve()
                if REC in p.parents: p.unlink(missing_ok=True)
                c.execute("DELETE FROM recordings WHERE id=?",(r["id"],))
            for r in c.execute("SELECT id,snapshot FROM motion_events WHERE occurred_at<?",(cutoff,)).fetchall():
                if r["snapshot"]:
                    p=Path(r["snapshot"]).resolve()
                    if EVT in p.parents: p.unlink(missing_ok=True)
                c.execute("DELETE FROM motion_events WHERE id=?",(r["id"],))
        index_files()

@app.on_event("startup")
def startup():
    REC.mkdir(parents=True,exist_ok=True); EVT.mkdir(parents=True,exist_ok=True); init_db()
    for cam in CAMS:
        for fn,args in [(recorder_loop,(cam,)),(motion_loop,(cam,))]:
            t=threading.Thread(target=fn,args=args,daemon=True); t.start(); THREADS.append(t)
    t=threading.Thread(target=retention_loop,daemon=True); t.start(); THREADS.append(t)

@app.on_event("shutdown")
def shutdown():
    STOP.set()
    for p in PROCS.values():
        if p.poll() is None: p.terminate()

@app.get("/health")
def health():
    return {"status":"ok","resolution":"854x480","codec":"H.264","retention_days":RET,"segment_seconds":SEG,
            "recording_processes":{k:v.poll() is None for k,v in PROCS.items()}}

@app.get("/api/v1/cameras",dependencies=[Depends(auth)])
def cameras():
    return [{"camera_id":cam,"recording_process_running":bool(PROCS.get(cam) and PROCS[cam].poll() is None),"resolution":"854x480","codec":"H.264"} for cam in CAMS]

@app.get("/api/v1/recordings",dependencies=[Depends(auth)])
def recordings(camera_id:str=Query(...),limit:int=Query(100,ge=1,le=500)):
    if camera_id not in CAMS: raise HTTPException(404,"Camera not found")
    index_files()
    with conn() as c: rows=c.execute("SELECT id,camera_id,started_at,path,size_bytes FROM recordings WHERE camera_id=? ORDER BY started_at DESC LIMIT ?",(camera_id,limit)).fetchall()
    return [dict(r) for r in rows if Path(r["path"]).is_file()]

@app.get("/api/v1/recordings/{rid}/playback",dependencies=[Depends(auth)])
def playback(rid:int):
    with conn() as c: row=c.execute("SELECT path FROM recordings WHERE id=?",(rid,)).fetchone()
    if not row: raise HTTPException(404,"Recording not found")
    p=Path(row["path"]).resolve()
    if REC not in p.parents or not p.is_file(): raise HTTPException(404,"Recording unavailable")
    return FileResponse(p,media_type="video/mp4",filename=p.name)

@app.get("/api/v1/events",dependencies=[Depends(auth)])
def events(camera_id:str=Query(...),limit:int=Query(100,ge=1,le=500)):
    if camera_id not in CAMS: raise HTTPException(404,"Camera not found")
    with conn() as c: rows=c.execute("SELECT id,camera_id,occurred_at,snapshot,motion_pixels FROM motion_events WHERE camera_id=? ORDER BY occurred_at DESC LIMIT ?",(camera_id,limit)).fetchall()
    return [dict(r) for r in rows]

@app.get("/api/v1/events/{eid}/snapshot",dependencies=[Depends(auth)])
def snapshot(eid:int):
    with conn() as c: row=c.execute("SELECT snapshot FROM motion_events WHERE id=?",(eid,)).fetchone()
    if not row or not row["snapshot"]: raise HTTPException(404,"Snapshot not found")
    p=Path(row["snapshot"]).resolve()
    if EVT not in p.parents or not p.is_file(): raise HTTPException(404,"Snapshot unavailable")
    return FileResponse(p,media_type="image/jpeg")
