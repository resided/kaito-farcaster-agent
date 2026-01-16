"""
FastAPI Backend for Kaito Farcaster Agent
Production-ready API with Farcaster auth and Neynar integration
"""
import os
import hmac
import hashlib
from datetime import datetime
from typing import Optional, List
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Header, Depends, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# Environment variables
NEYNAR_API_URL = "https://api.neynar.com/v2/farcaster"
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
NEYNAR_API_KEY = os.getenv("NEYNAR_API_KEY")
NEYNAR_SIGNER_UUID = os.getenv("NEYNAR_SIGNER_UUID")  # Required for posting
APP_FID = os.getenv("APP_FID")
JWT_SECRET = os.getenv("JWT_SECRET", "your-secret-key-change-in-production")

# Allowed origins for CORS (update for production)
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,https://frontend-weld-mu-91.vercel.app").split(",")

# Initialize clients
openai_client = OpenAI(api_key=OPENAI_API_KEY)

# In-memory storage (use Redis/DB in production)
pending_posts: dict[str, list] = {}  # fid -> list of pending posts
approved_posts: dict[str, list] = {}  # fid -> list of approved posts


# Pydantic Models
class FarcasterUser(BaseModel):
    fid: int
    username: str
    display_name: Optional[str] = None
    pfp_url: Optional[str] = None
    custody_address: Optional[str] = None


class GenerateContentRequest(BaseModel):
    topic: Optional[str] = None
    style: str = Field(default="insightful", description="Style: insightful, witty, technical, casual")


class GeneratedContent(BaseModel):
    text: str
    topic: Optional[str]
    style: str
    timestamp: str


class QueuedPost(BaseModel):
    id: str
    text: str
    context: str
    timestamp: str
    status: str = "pending"


class ApprovePostRequest(BaseModel):
    post_id: str
    parent_hash: Optional[str] = None
    channel_id: Optional[str] = None


class PostCastRequest(BaseModel):
    text: str
    parent_hash: Optional[str] = None
    channel_id: Optional[str] = None
    embeds: Optional[List[str]] = None


class CastResponse(BaseModel):
    success: bool
    hash: Optional[str] = None
    error: Optional[str] = None


# Auth dependency - verify Farcaster auth
async def verify_farcaster_auth(
    x_farcaster_fid: str = Header(None, alias="X-Farcaster-FID"),
    x_farcaster_signature: str = Header(None, alias="X-Farcaster-Signature"),
) -> FarcasterUser:
    """
    Verify Farcaster authentication from frontend.
    In production, this should verify the signature against Farcaster's auth.
    """
    if not x_farcaster_fid:
        raise HTTPException(status_code=401, detail="Missing Farcaster FID")
    
    # TODO: In production, verify signature with @farcaster/auth-kit
    # For now, trust the FID and fetch user details from Neynar
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{NEYNAR_API_URL}/user/bulk",
                params={"fids": x_farcaster_fid},
                headers={"accept": "application/json", "x-api-key": NEYNAR_API_KEY},
            )
            if response.status_code == 200:
                data = response.json()
                users = data.get("users", [])
                if users:
                    user = users[0]
                    return FarcasterUser(
                        fid=user["fid"],
                        username=user.get("username", ""),
                        display_name=user.get("display_name"),
                        pfp_url=user.get("pfp_url"),
                        custody_address=user.get("custody_address"),
                    )
    except Exception as e:
        print(f"Error fetching user: {e}")
    
    raise HTTPException(status_code=401, detail="Invalid Farcaster authentication")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan - startup and shutdown"""
    print("🚀 Kaito Farcaster Agent API starting...")
    yield
    print("👋 Shutting down...")


# FastAPI App
app = FastAPI(
    title="Kaito Farcaster Agent API",
    description="AI-powered Farcaster companion - Generate, approve, and post intelligent content",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Health check
@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "version": "1.0.0",
    }


# Auth endpoints
@app.get("/api/auth/me", response_model=FarcasterUser)
async def get_current_user(user: FarcasterUser = Depends(verify_farcaster_auth)):
    """Get current authenticated user"""
    return user


@app.post("/api/auth/verify")
async def verify_auth(user: FarcasterUser = Depends(verify_farcaster_auth)):
    """Verify Farcaster authentication"""
    return {"verified": True, "user": user}


# Content Generation
@app.post("/api/generate", response_model=GeneratedContent)
async def generate_content(
    request: GenerateContentRequest,
    user: FarcasterUser = Depends(verify_farcaster_auth),
):
    """Generate AI content for a Farcaster cast"""
    style_prompts = {
        "insightful": "Be thoughtful and add genuine value with unique perspectives.",
        "witty": "Be clever and humorous while staying smart.",
        "technical": "Focus on technical details and accuracy.",
        "casual": "Keep it relaxed and conversational.",
    }
    
    style_modifier = style_prompts.get(request.style, style_prompts["insightful"])
    
    if request.topic:
        prompt = f"Write a Farcaster cast (max 320 characters) about {request.topic}. {style_modifier}"
    else:
        prompt = f"""Write a Farcaster cast (max 320 characters) on a trending topic in crypto/AI/web3. 
        {style_modifier} Be authentic, not promotional."""
    
    try:
        response = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": f"You are @{user.username} on Farcaster. Write authentic, engaging casts under 320 characters. No hashtags. No emojis unless fitting the style.",
                },
                {"role": "user", "content": prompt},
            ],
            max_tokens=150,
            temperature=0.8,
        )
        
        generated_text = response.choices[0].message.content.strip()
        
        # Ensure it's under 320 chars
        if len(generated_text) > 320:
            generated_text = generated_text[:317] + "..."
        
        return GeneratedContent(
            text=generated_text,
            topic=request.topic,
            style=request.style,
            timestamp=datetime.now().isoformat(),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Generation failed: {str(e)}")


# Queue Management
@app.post("/api/queue", response_model=QueuedPost)
async def queue_post(
    request: GenerateContentRequest,
    user: FarcasterUser = Depends(verify_farcaster_auth),
):
    """Generate and queue a post for approval"""
    content = await generate_content(request, user)
    
    post_id = f"{user.fid}_{datetime.now().timestamp()}"
    queued = QueuedPost(
        id=post_id,
        text=content.text,
        context=request.topic or "general",
        timestamp=content.timestamp,
        status="pending",
    )
    
    if str(user.fid) not in pending_posts:
        pending_posts[str(user.fid)] = []
    pending_posts[str(user.fid)].append(queued.model_dump())
    
    return queued


@app.get("/api/queue", response_model=List[QueuedPost])
async def get_queue(user: FarcasterUser = Depends(verify_farcaster_auth)):
    """Get all pending posts for the user"""
    posts = pending_posts.get(str(user.fid), [])
    return [QueuedPost(**p) for p in posts]


@app.delete("/api/queue/{post_id}")
async def remove_from_queue(
    post_id: str,
    user: FarcasterUser = Depends(verify_farcaster_auth),
):
    """Remove a post from the queue"""
    fid = str(user.fid)
    if fid in pending_posts:
        pending_posts[fid] = [p for p in pending_posts[fid] if p["id"] != post_id]
        return {"success": True}
    raise HTTPException(status_code=404, detail="Post not found")


# Posting via Neynar
@app.post("/api/post", response_model=CastResponse)
async def post_cast(
    request: PostCastRequest,
    user: FarcasterUser = Depends(verify_farcaster_auth),
):
    """
    Post a cast to Farcaster via Neynar.
    Requires NEYNAR_SIGNER_UUID to be configured.
    """
    if not NEYNAR_SIGNER_UUID:
        raise HTTPException(
            status_code=500,
            detail="Neynar signer not configured. Set NEYNAR_SIGNER_UUID env var.",
        )
    
    try:
        async with httpx.AsyncClient() as client:
            payload = {
                "signer_uuid": NEYNAR_SIGNER_UUID,
                "text": request.text,
            }
            
            if request.parent_hash:
                payload["parent"] = request.parent_hash
            
            if request.channel_id:
                payload["channel_id"] = request.channel_id
            
            if request.embeds:
                payload["embeds"] = [{"url": url} for url in request.embeds]
            
            response = await client.post(
                f"{NEYNAR_API_URL}/cast",
                json=payload,
                headers={
                    "accept": "application/json",
                    "content-type": "application/json",
                    "x-api-key": NEYNAR_API_KEY,
                },
            )
            
            if response.status_code == 200:
                data = response.json()
                cast = data.get("cast", {})
                return CastResponse(
                    success=True,
                    hash=cast.get("hash"),
                )
            else:
                error_detail = response.json().get("message", response.text)
                return CastResponse(success=False, error=error_detail)
                
    except Exception as e:
        return CastResponse(success=False, error=str(e))


@app.post("/api/approve", response_model=CastResponse)
async def approve_and_post(
    request: ApprovePostRequest,
    user: FarcasterUser = Depends(verify_farcaster_auth),
):
    """Approve a queued post and publish it"""
    fid = str(user.fid)
    
    # Find the post
    if fid not in pending_posts:
        raise HTTPException(status_code=404, detail="No posts in queue")
    
    post = None
    for p in pending_posts[fid]:
        if p["id"] == request.post_id:
            post = p
            break
    
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    
    # Post it
    result = await post_cast(
        PostCastRequest(
            text=post["text"],
            parent_hash=request.parent_hash,
            channel_id=request.channel_id,
        ),
        user,
    )
    
    if result.success:
        # Remove from pending, add to approved
        pending_posts[fid] = [p for p in pending_posts[fid] if p["id"] != request.post_id]
        if fid not in approved_posts:
            approved_posts[fid] = []
        approved_posts[fid].append({**post, "hash": result.hash, "posted_at": datetime.now().isoformat()})
    
    return result


# Trending & Feed
@app.get("/api/trending")
async def get_trending(limit: int = 10):
    """Get trending casts from Farcaster"""
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                f"{NEYNAR_API_URL}/feed/trending",
                params={"limit": limit},
                headers={"accept": "application/json", "x-api-key": NEYNAR_API_KEY},
            )
            if response.status_code == 200:
                return response.json()
            return {"casts": []}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/mentions")
async def get_mentions(user: FarcasterUser = Depends(verify_farcaster_auth)):
    """Get mentions for the authenticated user"""
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                f"{NEYNAR_API_URL}/feed/notifications",
                params={"fid": user.fid, "type": "mentions"},
                headers={"accept": "application/json", "x-api-key": NEYNAR_API_KEY},
            )
            if response.status_code == 200:
                return response.json()
            return {"notifications": []}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# Reply generation
@app.post("/api/generate-reply")
async def generate_reply(
    cast_text: str,
    user: FarcasterUser = Depends(verify_farcaster_auth),
):
    """Generate an AI reply to a cast"""
    try:
        response = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": f"You are @{user.username} replying to a Farcaster cast. Be thoughtful, add value, keep it under 320 characters. No hashtags.",
                },
                {"role": "user", "content": f"Write a reply to: {cast_text}"},
            ],
            max_tokens=100,
            temperature=0.7,
        )
        
        reply_text = response.choices[0].message.content.strip()
        if len(reply_text) > 320:
            reply_text = reply_text[:317] + "..."
        
        return {"reply": reply_text}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run("api:app", host="0.0.0.0", port=port, reload=True)
