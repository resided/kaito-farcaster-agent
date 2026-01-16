#!/usr/bin/env python3
"""
Create a Neynar managed signer for Farcaster posting.
Run this script to get your NEYNAR_SIGNER_UUID.

Usage:
    python create_signer.py

Requires NEYNAR_API_KEY in .env or as environment variable.
"""
import os
import httpx
from dotenv import load_dotenv

load_dotenv()

NEYNAR_API_KEY = os.getenv("NEYNAR_API_KEY")

def create_signer():
    if not NEYNAR_API_KEY:
        print("❌ NEYNAR_API_KEY not found!")
        print("   Set it in .env or export NEYNAR_API_KEY=your-key")
        return None
    
    print("🔑 Creating Neynar managed signer...")
    
    with httpx.Client(timeout=30.0) as client:
        # Step 1: Create signer
        response = client.post(
            "https://api.neynar.com/v2/farcaster/signer",
            headers={
                "accept": "application/json",
                "x-api-key": NEYNAR_API_KEY,
            },
        )
        
        if response.status_code != 200:
            print(f"❌ Failed to create signer: {response.text}")
            return None
        
        data = response.json()
        signer_uuid = data.get("signer_uuid")
        public_key = data.get("public_key")
        status = data.get("status")
        
        print(f"\n✅ Signer created!")
        print(f"   UUID: {signer_uuid}")
        print(f"   Public Key: {public_key}")
        print(f"   Status: {status}")
        
        if status == "pending_approval":
            # Get the approval URL
            print("\n⚠️  Signer needs approval from your Farcaster account!")
            print("   Opening approval flow...")
            
            # Register the signer with your FID
            fid = os.getenv("APP_FID", "342433")
            
            # Get signed key request
            register_response = client.post(
                "https://api.neynar.com/v2/farcaster/signer/signed_key",
                headers={
                    "accept": "application/json",
                    "content-type": "application/json",
                    "x-api-key": NEYNAR_API_KEY,
                },
                json={
                    "signer_uuid": signer_uuid,
                    "app_fid": int(fid),
                }
            )
            
            if register_response.status_code == 200:
                reg_data = register_response.json()
                deep_link = reg_data.get("signer_approval_url")
                if deep_link:
                    print(f"\n📱 Approve in Warpcast:")
                    print(f"   {deep_link}")
                    print("\n   Or scan the QR code in Warpcast mobile app.")
            
        print(f"\n📋 Add this to your .env or Render environment:")
        print(f"   NEYNAR_SIGNER_UUID={signer_uuid}")
        
        return signer_uuid

if __name__ == "__main__":
    create_signer()
