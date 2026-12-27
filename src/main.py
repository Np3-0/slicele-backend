from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from workers import WorkerEntrypoint, Response, asgi
from supabase import create_client, Client, AuthError
import logging

app = FastAPI()
Default = asgi.entrypoint(app)
bearer = HTTPBearer()

def get_admin_client(req: Request) -> Client:
    env = req.scope['env']
    return create_client(env.SUPABASE_URL, env.SECRET_KEY)

@app.get("/test")
def print_something():
    return "HI"

def cur_user_id(creds: HTTPAuthorizationCredentials = Depends(bearer), supabase: Client = Depends(get_admin_client)) -> str:
    try:
        res = supabase.auth.get_user(creds.credentials)
    except AuthError as e:
        logging.error("get user failed %s", e)
        raise HTTPException(401, "Invalid or Expired Token")
    if not res or not res.user:
        raise HTTPException(401, "No user for this token")
    return res.user.id

@app.delete("/delete_account", status_code = 204)
def delete_account(id: str = Depends(cur_user_id), supabase: Client = Depends(get_admin_client)):
    try:
        supabase.table("users").delete().eq("user_id", id).execute()
        supabase.auth.admin.delete_user(id)
    except Exception as e:
        logging.exception("Account deletion fail: %s", e)
        raise HTTPException(500, "Could not delete account.")