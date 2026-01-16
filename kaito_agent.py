import os
import time
import httpx
import schedule
from datetime import datetime
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

NEYNAR_API_URL = "https://api.neynar.com/v2/farcaster"
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
NEYNAR_API_KEY = os.getenv("NEYNAR_API_KEY")
APP_FID = os.getenv("APP_FID")

client = OpenAI(api_key=OPENAI_API_KEY)

headers = {
    "accept": "application/json",
    "x-api-key": NEYNAR_API_KEY,
}

class KaitoFarcasterAgent:
    def __init__(self):
        self.pending_posts = []
        self.approved_posts = []

    def generate_content(self, topic: str = None) -> str:
        """Generate AI content for Farr post"""
        if topic:
            prompt = f"Write a thoughtful, engaging Farr cast (max 320 characters) about {topic}. Make it conversational and authentic."
        else:
            prompt = """Write a thoughtful, engaging Farr cast (max 320 characters) on a trending topic in crypto/AI/web3. 
            Be insightful, conversational, and add value. Avoid generic statements."""
        
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a smart, witty Farr user who posts valuable insights. Keep it under 320 characters. Be authentic, not promotional."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=150
        )
        return response.choices[0].message.content.strip()

    def get_trending_casts(self) -> list:
        """Fetch trending casts from Farr"""
        try:
            with httpx.Client(timeout=30.0) as http_client:
                response = http_client.get(
                    f"{NEYNAR_API_URL}/feed/trending",
                    headers=headers,
                )
                if response.status_code == 200:
                    data = response.json()
                    return data.get("casts", [])[:10]
                return []
        except Exception as e:
            print(f"Error fetching trending: {e}")
            return []

    def get_mentions(self) -> list:
        """Get mentions for the app FID"""
        try:
            with httpx.Client(timeout=30.0) as http_client:
                response = http_client.get(
                    f"{NEYNAR_API_URL}/casts",
                    params={"mentioned_fid": APP_FID, "limit": 10},
                    headers=headers,
                )
                if response.status_code == 200:
                    data = response.json()
                    return data.get("casts", [])
                return []
        except Exception as e:
            print(f"Error fetching mentions: {e}")
            return []

    def generate_reply(self, cast_content: str) -> str:
        """Generate AI reply to a cast"""
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are replying to a Farr cast. Be thoughtful, add value, keep it under 320 characters."},
                {"role": "user", "content": f"Reply to this cast: {cast_content}"}
            ],
            max_tokens=100
        )
        return response.choices[0].message.content.strip()

    def post_cast(self, text: str, parent_hash: str = None) -> dict:
        """Post a cast (requires human approval first)"""
        try:
            with httpx.Client(timeout=30.0) as http_client:
                payload = {
                    "text": text,
                    "fid": int(APP_FID),
                }
                if parent_hash:
                    payload["parent_cast_id"] = parent_hash
                
                response = http_client.post(
                    f"{NEYNAR_API_URL}/casts",
                    json=payload,
                    headers=headers,
                )
                return {"success": response.status_code == 200, "response": response.json()}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def queue_for_approval(self, text: str, context: str = ""):
        """Queue a post for human approval"""
        self.pending_posts.append({
            "text": text,
            "context": context,
            "timestamp": datetime.now().isoformat()
        })

    def approve_post(self, index: int, parent_hash: str = None) -> dict:
        """Approve and post a queued item"""
        if 0 <= index < len(self.pending_posts):
            post = self.pending_posts.pop(index)
            result = self.post_cast(post["text"], parent_hash)
            self.approved_posts.append({**post, "result": result})
            return result
        return {"success": False, "error": "Invalid index"}

    def scheduled_post(self):
        """Generate and queue a scheduled post"""
        print(f"[{datetime.now()}] Generating scheduled post...")
        content = self.generate_content()
        self.queue_for_approval(content, "scheduled_post")
        print(f"Queued: {content[:50]}...")

    def run_scheduler(self):
        """Run the posting scheduler"""
        schedule.every(4).hours.do(self.scheduled_post)
        print("Scheduler started. Posts will be queued for approval.")
        while True:
            schedule.run_pending()
            time.sleep(60)

if __name__ == "__main__":
    agent = KaitoFarcasterAgent()
    
    print("Kaito Farr Agent - Starting...")
    print("\nCommands:")
    print("  1. Generate content for approval")
    print("  2. View trending topics")
    print("  3. View pending approvals")
    print("  4. Approve and post next queued")
    print("  5. Start auto-scheduler")
    print("  q. Quit")
    
    while True:
        cmd = input("\n> ").strip().lower()
        
        if cmd == "1":
            topic = input("Topic (optional): ").strip() or None
            content = agent.generate_content(topic)
            print(f"\nGenerated:\n{content}")
            agent.queue_for_approval(content, topic or "general")
            print("(Added to approval queue)")
        
        elif cmd == "2":
            trending = agent.get_trending_casts()
            print("\nTrending casts:")
            for i, cast in enumerate(trending):
                print(f"{i+1}. {cast.get('text', '')[:100]}...")
        
        elif cmd == "3":
            print(f"\nPending posts ({len(agent.pending_posts)}):")
            for i, post in enumerate(agent.pending_posts):
                print(f"{i+1}. [{post['context']}] {post['text'][:50]}...")
        
        elif cmd == "4":
            if agent.pending_posts:
                result = agent.approve_post(0)
                print(f"Posted: {result}")
            else:
                print("No pending posts")
        
        elif cmd == "5":
            print("Starting scheduler (Ctrl+C to stop)...")
            try:
                agent.run_scheduler()
            except KeyboardInterrupt:
                print("\nScheduler stopped")
        
        elif cmd == "q":
            break
