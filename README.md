# Kaito Farcaster Agent 🤖

AI-powered Farcaster companion that generates, queues, and posts intelligent content with human-in-the-loop approval.

**Frontend**: [SelfAI on GitHub](https://github.com/resided/SelfAI) | [Live Demo](https://frontend-weld-mu-91.vercel.app)

## Features

- 🧠 **AI Content Generation** - GPT-4o-mini powered cast creation
- ✅ **Human-in-the-Loop** - Queue and approve posts before publishing
- 🔐 **Farcaster Auth** - Sign in with your Farcaster account
- 📡 **Neynar Integration** - Post directly to Farcaster
- 🔥 **Trending Feed** - View what's hot on Farcaster
- 💬 **Smart Replies** - AI-generated contextual replies

## Quick Start

### 1. Clone & Install

```bash
git clone https://github.com/resided/SelfAI.git
cd kaito-farcaster-agent

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env with your API keys
```

Required environment variables:
- `OPENAI_API_KEY` - Get from [OpenAI](https://platform.openai.com/api-keys)
- `NEYNAR_API_KEY` - Get from [Neynar](https://neynar.com/)
- `NEYNAR_SIGNER_UUID` - Create at [Neynar Dev Portal](https://dev.neynar.com/)

### 3. Run Locally

```bash
# Development mode with auto-reload
python api.py

# Or with uvicorn directly
uvicorn api:app --reload --port 8000
```

API docs available at: `http://localhost:8000/docs`

---

## Production Deployment

### Option A: Railway (Recommended)

1. **Connect GitHub**: Push code to GitHub, connect to [Railway](https://railway.app/)

2. **Add Environment Variables** in Railway dashboard:
   - `OPENAI_API_KEY`
   - `NEYNAR_API_KEY`
   - `NEYNAR_SIGNER_UUID`
   - `APP_FID`
   - `ALLOWED_ORIGINS` (your frontend URL)

3. **Deploy**: Railway auto-detects the `railway.json` config

### Option B: Render

1. **Create Web Service** at [Render](https://render.com/)

2. **Connect Repo** and select Python environment

3. **Build Command**: `pip install -r requirements.txt`

4. **Start Command**: `gunicorn api:app --workers 2 --worker-class uvicorn.workers.UvicornWorker --bind 0.0.0.0:$PORT`

5. **Add Environment Variables** in Render dashboard

### Option C: Docker

```bash
docker build -t kaito-agent .
docker run -p 8000:8000 --env-file .env kaito-agent
```

---

## Frontend Integration (SelfAI)

The [SelfAI frontend](https://github.com/resided/SelfAI) is a Next.js app that connects to this backend.

### 1. Add Farcaster Auth Kit

In your Next.js frontend, install the auth kit:

```bash
npm install @farcaster/auth-kit viem
```

### 2. Configure Auth Provider

Create `providers/AuthProvider.tsx`:

```tsx
'use client';

import { AuthKitProvider } from '@farcaster/auth-kit';
import '@farcaster/auth-kit/styles.css';

const config = {
  rpcUrl: 'https://mainnet.optimism.io',
  domain: 'your-app-domain.com',
  siweUri: 'https://your-app-domain.com/login',
};

export function AuthProvider({ children }: { children: React.ReactNode }) {
  return <AuthKitProvider config={config}>{children}</AuthKitProvider>;
}
```

### 3. Sign In Button Component

```tsx
'use client';

import { SignInButton, useProfile } from '@farcaster/auth-kit';

export function FarcasterLogin() {
  const { isAuthenticated, profile } = useProfile();

  if (isAuthenticated) {
    return (
      <div className="flex items-center gap-3">
        <img src={profile?.pfpUrl} className="w-8 h-8 rounded-full" />
        <span>@{profile?.username}</span>
      </div>
    );
  }

  return <SignInButton />;
}
```

### 4. Connect to Backend API

Create `lib/api.ts`:

```typescript
const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

export async function apiClient(
  endpoint: string,
  options: RequestInit = {},
  fid?: number
) {
  const headers: HeadersInit = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };

  if (fid) {
    headers['X-Farcaster-FID'] = String(fid);
  }

  const response = await fetch(`${API_URL}${endpoint}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    throw new Error(`API error: ${response.status}`);
  }

  return response.json();
}

// Generate content
export const generateContent = (fid: number, topic?: string, style?: string) =>
  apiClient('/api/generate', {
    method: 'POST',
    body: JSON.stringify({ topic, style }),
  }, fid);

// Get queue
export const getQueue = (fid: number) =>
  apiClient('/api/queue', {}, fid);

// Approve and post
export const approvePost = (fid: number, postId: string, channelId?: string) =>
  apiClient('/api/approve', {
    method: 'POST',
    body: JSON.stringify({ post_id: postId, channel_id: channelId }),
  }, fid);

// Get trending
export const getTrending = () =>
  apiClient('/api/trending');
```

### 5. Wire Up the Approve Button

```tsx
'use client';

import { useProfile } from '@farcaster/auth-kit';
import { approvePost } from '@/lib/api';
import { useState } from 'react';

export function ApproveButton({ postId }: { postId: string }) {
  const { profile } = useProfile();
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<{ success: boolean; hash?: string } | null>(null);

  const handleApprove = async () => {
    if (!profile?.fid) return;
    
    setLoading(true);
    try {
      const res = await approvePost(profile.fid, postId);
      setResult(res);
    } catch (err) {
      console.error('Failed to post:', err);
    } finally {
      setLoading(false);
    }
  };

  if (result?.success) {
    return (
      <a 
        href={`https://warpcast.com/~/conversations/${result.hash}`}
        target="_blank"
        className="text-green-500"
      >
        ✓ Posted! View on Warpcast
      </a>
    );
  }

  return (
    <button
      onClick={handleApprove}
      disabled={loading}
      className="px-4 py-2 bg-purple-600 text-white rounded-lg hover:bg-purple-700 disabled:opacity-50"
    >
      {loading ? 'Posting...' : 'Approve & Post'}
    </button>
  );
}
```

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |
| GET | `/api/auth/me` | Get current user |
| POST | `/api/generate` | Generate AI content |
| GET | `/api/queue` | Get pending posts |
| POST | `/api/queue` | Generate & queue a post |
| DELETE | `/api/queue/{id}` | Remove from queue |
| POST | `/api/approve` | Approve & publish post |
| POST | `/api/post` | Direct post to Farcaster |
| GET | `/api/trending` | Get trending casts |
| GET | `/api/mentions` | Get user mentions |
| POST | `/api/generate-reply` | Generate AI reply |

---

## Neynar Signer Setup

To post casts, you need a Neynar managed signer:

1. Go to [dev.neynar.com](https://dev.neynar.com/)
2. Create or select your app
3. Navigate to **Signers** → **Create Signer**
4. The user must approve the signer via Warpcast
5. Copy the `signer_uuid` to your `.env`

See [Neynar Docs](https://docs.neynar.com/docs/write-to-farcaster-with-neynar-managed-signers) for details.

---

## Architecture

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│                 │     │                 │     │                 │
│  Next.js        │────▶│  FastAPI        │────▶│  Neynar API     │
│  Frontend       │     │  Backend        │     │  (Farcaster)    │
│                 │     │                 │     │                 │
└─────────────────┘     └─────────────────┘     └─────────────────┘
        │                       │
        │                       │
        ▼                       ▼
┌─────────────────┐     ┌─────────────────┐
│  Farcaster      │     │  OpenAI         │
│  Auth Kit       │     │  GPT-4o-mini    │
└─────────────────┘     └─────────────────┘
```

---

## CLI Mode

For testing without the frontend:

```bash
python kaito_agent.py
```

Commands:
- `1` - Generate content for approval
- `2` - View trending topics
- `3` - View pending approvals
- `4` - Approve and post
- `5` - Start auto-scheduler
- `q` - Quit

---

## License

MIT

---

Built for the Farcaster community 💜
