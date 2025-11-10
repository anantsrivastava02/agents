"""
Create a LiveKit room and generate access tokens
"""

import os
import asyncio
import aiohttp
from dotenv import load_dotenv
from livekit.api import AccessToken, VideoGrants
from livekit.api.room_service import RoomService, CreateRoomRequest

# Load environment variables
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

async def create_room_and_token():
    """Create a room and generate access token"""

    # Get credentials from .env
    livekit_url = os.getenv('LIVEKIT_URL')
    api_key = os.getenv('LIVEKIT_API_KEY')
    api_secret = os.getenv('LIVEKIT_API_SECRET')

    if not all([livekit_url, api_key, api_secret]):
        print("ERROR: Missing LiveKit credentials in .env file")
        return

    print(f"\nConnecting to LiveKit: {livekit_url}")
    print(f"API Key: {api_key}")

    # Define room name
    room_name = "test-intelligent-agent"

    # Create aiohttp session
    async with aiohttp.ClientSession() as session:
        # Initialize the room service
        room_service = RoomService(session, livekit_url, api_key, api_secret)

        try:
            # Try to create the room
            room = await room_service.create_room(
                CreateRoomRequest(
                    name=room_name,
                    empty_timeout=300,  # Room closes after 5 minutes of being empty
                    max_participants=10
                )
            )
            print(f"\n[SUCCESS] Room created successfully: {room_name}")
            print(f"   Room SID: {room.sid}")
        except Exception as e:
            if "already exists" in str(e).lower():
                print(f"\n[SUCCESS] Room already exists: {room_name}")
            else:
                print(f"\n[WARNING] Error creating room: {e}")
                print(f"   Room may already exist: {room_name}")

    # Generate access token for participant
    token = AccessToken(api_key, api_secret)
    token.with_identity("test-user")
    token.with_name("Test User")
    token.with_grants(VideoGrants(
        room_join=True,
        room=room_name,
        can_publish=True,
        can_subscribe=True,
    ))

    access_token = token.to_jwt()

    print(f"\n{'='*60}")
    print("ROOM INFORMATION")
    print(f"{'='*60}")
    print(f"Room Name: {room_name}")
    print(f"LiveKit URL: {livekit_url}")
    print(f"\nAccess Token (for joining):")
    print(access_token)
    print(f"{'='*60}")

    # Generate the join URL
    # Remove wss:// or ws:// and add https://
    http_url = livekit_url.replace('wss://', 'https://').replace('ws://', 'http://')

    print(f"\nJoin URL:")
    print(f"{http_url}?token={access_token}")

    print(f"\nYou can now:")
    print(f"   1. Go to: https://meet.livekit.io/custom")
    print(f"   2. Enter LiveKit URL: {livekit_url}")
    print(f"   3. Enter Token: {access_token}")
    print(f"   4. Click 'Connect'")

    print(f"\nOR use the LiveKit Playground:")
    print(f"   https://agents-playground.livekit.io/#/")

    return room_name, access_token


if __name__ == "__main__":
    asyncio.run(create_room_and_token())
