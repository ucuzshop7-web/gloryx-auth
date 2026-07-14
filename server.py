import asyncio
import sqlite3
import secrets
import os
from datetime import datetime, timedelta, timezone
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="GloryX Auth")

@app.get("/")
async def root():
    return {"status": "ok", "service": "GloryX Auth"}
DB_PATH = os.path.join(os.path.dirname(__file__), "keys.db")
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "changeme")

def init_db():
    con = sqlite3.connect(DB_PATH)
    con.execute("""
        CREATE TABLE IF NOT EXISTS keys (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key TEXT UNIQUE NOT NULL,
            duration TEXT NOT NULL,
            created_at TEXT NOT NULL,
            expires_at TEXT,
            used INTEGER DEFAULT 0,
            hwid TEXT,
            revoked INTEGER DEFAULT 0,
            last_verified TEXT
        )
    """)
    con.commit()
    con.close()

def gen_key():
    return "-".join(secrets.token_hex(8).upper()[i:i+4] for i in range(0, 16, 4))

DURATION_MS = {
    "1d": 86400000, "7d": 604800000, "30d": 2592000000,
}

def admin_required(body: dict):
    if body.get("admin_token") != ADMIN_TOKEN:
        raise HTTPException(status_code=401, detail="Unauthorized")

class VerifyReq(BaseModel):
    key: str
    hwid: str = ""

class GenReq(BaseModel):
    admin_token: str
    duration: str

class KeyOpReq(BaseModel):
    admin_token: str
    key: str

class AdminReq(BaseModel):
    admin_token: str

@app.post("/api/verify")
async def verify(req: VerifyReq):
    con = sqlite3.connect(DB_PATH)
    row = con.execute("SELECT * FROM keys WHERE key = ?", (req.key.upper(),)).fetchone()
    if not row:
        con.close()
        return {"success": False, "message": "Invalid key"}
    if row[7]:  # revoked
        con.close()
        return {"success": False, "message": "Key revoked"}
    now = datetime.now(timezone.utc).isoformat()
    if row[4] and row[4] != "lifetime" and now > row[4]:
        con.close()
        return {"success": False, "message": "Key expired"}
    if row[5] and row[6] and row[6] != req.hwid:
        con.close()
        return {"success": False, "message": "Key in use on another machine"}
    if not row[5]:
        con.execute("UPDATE keys SET used = 1, hwid = ?, last_verified = ? WHERE key = ?",
                    (req.hwid, now, req.key.upper()))
    else:
        con.execute("UPDATE keys SET last_verified = ? WHERE key = ?", (now, req.key.upper()))
    con.commit()
    con.close()
    return {"success": True, "message": "Key valid", "expires_at": row[4]}

@app.post("/api/generate")
async def generate(req: GenReq):
    admin_required(req.dict())
    if req.duration not in DURATION_MS and req.duration != "lifetime":
        if req.duration.endswith("d"):
            try:
                days = int(req.duration[:-1])
                DURATION_MS[req.duration] = days * 86400000
            except:
                return {"success": False, "message": "Invalid duration"}
        else:
            return {"success": False, "message": "Invalid duration"}
    new_key = gen_key()
    now = datetime.now(timezone.utc)
    if req.duration == "lifetime":
        expires = "lifetime"
    else:
        ms = DURATION_MS.get(req.duration, 604800000)
        expires = (now + timedelta(milliseconds=ms)).isoformat()
    con = sqlite3.connect(DB_PATH)
    try:
        con.execute("INSERT INTO keys (key, duration, created_at, expires_at) VALUES (?, ?, ?, ?)",
                    (new_key, req.duration, now.isoformat(), expires))
        con.commit()
    except:
        con.close()
        return {"success": False, "message": "Failed to create key"}
    con.close()
    return {"success": True, "key": new_key, "expires_at": expires}

@app.post("/api/revoke")
async def revoke(req: KeyOpReq):
    admin_required(req.dict())
    con = sqlite3.connect(DB_PATH)
    cur = con.execute("UPDATE keys SET revoked = 1 WHERE key = ?", (req.key.upper(),))
    con.commit()
    affected = cur.rowcount
    con.close()
    if not affected:
        return {"success": False, "message": "Key not found"}
    return {"success": True, "message": "Key revoked"}

@app.post("/api/unrevoke")
async def unrevoke(req: KeyOpReq):
    admin_required(req.dict())
    con = sqlite3.connect(DB_PATH)
    cur = con.execute("UPDATE keys SET revoked = 0 WHERE key = ?", (req.key.upper(),))
    con.commit()
    affected = cur.rowcount
    con.close()
    if not affected:
        return {"success": False, "message": "Key not found"}
    return {"success": True, "message": "Key unrevoked"}

@app.post("/api/keys")
async def list_keys(req: AdminReq):
    admin_required(req.dict())
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute("SELECT * FROM keys ORDER BY created_at DESC").fetchall()
    con.close()
    return {"success": True, "keys": [dict(r) for r in rows]}

@app.post("/api/check")
async def check(req: KeyOpReq):
    admin_required(req.dict())
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    row = con.execute("SELECT * FROM keys WHERE key = ?", (req.key.upper(),)).fetchone()
    con.close()
    if not row:
        return {"success": False, "message": "Key not found"}
    return {"success": True, "key": dict(row)}

if __name__ == "__main__":
    init_db()
    import uvicorn
    port = int(os.getenv("PORT", 3000))
    print(f"[GloryX Auth] Server running on port {port}")
    print(f"[GloryX Auth] Admin token: {'CHANGE ME' if ADMIN_TOKEN == 'changeme' else 'set OK'}")
    uvicorn.run(app, host="0.0.0.0", port=port)
