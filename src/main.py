from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from workers import WorkerEntrypoint, asgi
from supabase import AuthError, AsyncClient, acreate_client
import logging
from datetime import datetime, timezone, timedelta

app = FastAPI()
bearer = HTTPBearer()

app.add_middleware(
    CORSMiddleware,
    allow_headers=["Authorization"],
    allow_methods=["DELETE"],
    allow_origins=["localhost:5173", "slicele.dev"]
)

def get_admin_client(req: Request) -> AsyncClient:
    env = req.scope['env']
    return acreate_client(env.SUPABASE_URL, env.SECRET_KEY)

async def get_files(supabase: AsyncClient, bucket_name: str, folder: datetime):
    files = []
    offset = 0
    
    while True:
        items = await supabase.storage.from_(bucket_name).list(
            folder, {
                "limit": 100,
                "offset": offset
            }
        )
        
        for item in items:
            if item["id"] is not None:
                files.append(f"{folder}/{item['name']}")
            
        if (len(items) < 100):
            return files
        offset += 100

async def delete_docs(supabase: AsyncClient, table: str, date: datetime):    
    res = await supabase.table(table).delete().eq("day", date).execute()
    return    

async def daily_switch(env):
    supabase = await acreate_client(env.SUPABASE_URL, env.SECRET_KEY)
    # get the date from a week ago
    today = datetime.now(timezone.utc).date()
    week_ago = today - timedelta(weeks=1)
    
    # get old images are delete them
    files = await get_files(supabase, "cad-photos", week_ago.isoformat())
    if files:
        pass
        res = await supabase.storage.from_("cad-photos").remove(files)
    await delete_docs(supabase, "posts", week_ago)
    return

async def cur_user_id(creds: HTTPAuthorizationCredentials = Depends(bearer), supabase: AsyncClient = Depends(get_admin_client)) -> str:
    try:
        res = supabase.auth.get_user(creds.credentials)
    except AuthError as e:
        logging.error("get user failed %s", e)
        raise HTTPException(401, "Invalid or Expired Token")
    if not res or not res.user:
        raise HTTPException(401, "No user for this token")
    return res.user.id

@app.delete("/delete_account", status_code = 204)
def delete_account(id: str = Depends(cur_user_id), supabase: AsyncClient = Depends(get_admin_client)):
    try:
        supabase.table("users").delete().eq("user_id", id).execute()
        supabase.auth.admin.delete_user(id)
    except Exception as e:
        logging.exception("Account deletion fail: %s", e)
        raise HTTPException(500, "Could not delete account.")
    
class Default(WorkerEntrypoint):
    async def fetch(self, request):
        return await asgi.fetch(app, request, self.env)
    
    async def scheduled(self, controller, env, ctx):
        await daily_switch(self.env)