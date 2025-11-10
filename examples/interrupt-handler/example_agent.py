"""
Example LiveKit Agent with Intelligent Interruption Handling
This shows how to use the interruption handler in a real agent.
"""

import asyncio
import logging
import os
from typing import Annotated
from dotenv import load_dotenv
from livekit import agents, rtc
from livekit.agents import JobContext, WorkerOptions, cli, llm, stt, tts, vad
from livekit.agents.voice import Agent
from livekit.plugins import deepgram, openai, silero

# Load environment variables from parent directory
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

# Import our custom modules
from interruption_handler import InterruptionHandler, InterruptionConfig
from agent_extension import patch_livekit_agent

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


async def entrypoint(ctx: JobContext):
    """Main entry point for the agent"""

    # Apply our intelligent interruption handling patch
    patch_livekit_agent()

    # Initialize room and participant
    await ctx.room.local_participant.publish_data("agent_ready")

    # Initialize components
    initial_ctx = llm.ChatContext().append(
        role="system",
        text=(
            "You are a helpful AI assistant. "
            "Your responses will be converted to speech. "
            "Keep your responses concise and natural."
        ),
    )

    # Set up the voice agent with our intelligent interruption handling
    agent = Agent(
        vad=silero.VAD.load(),
        stt=deepgram.STT(),
        llm=openai.LLM(),
        tts=openai.TTS(),
        chat_ctx=initial_ctx,
    )

    # Connect to the room
    agent.start(ctx.room)

    # Set up custom interruption configuration via environment
    setup_interruption_config()

    # Handle participant events
    @ctx.room.on("participant_connected")
    def on_participant_connected(participant: rtc.RemoteParticipant):
        logger.info(f"Participant connected: {participant.identity}")
        # Greet the participant
        asyncio.create_task(
            agent.say(
                f"Hello! I'm your AI assistant with intelligent interruption handling. "
                "I can ignore filler words like 'uh' and 'hmm' when I'm speaking, "
                "but I'll still respond to real interruptions. How can I help you today?",
                allow_interruptions=True
            )
        )

    # Log interruption statistics periodically
    async def log_stats():
        while True:
            await asyncio.sleep(30)  # Log every 30 seconds
            if hasattr(agent._activity, 'get_interruption_stats'):
                stats = agent._activity.get_interruption_stats()
                logger.info(f"Interruption stats: {stats}")

    asyncio.create_task(log_stats())


def setup_interruption_config():
    """Set up interruption configuration from environment"""

    # Default configuration
    default_ignored_words = "uh,umm,hmm,haan,ah,oh,eh,erm,uhh,um,hm,mm,mhm"

    # Set environment variables if not already set
    if not os.getenv('LIVEKIT_IGNORED_WORDS'):
        os.environ['LIVEKIT_IGNORED_WORDS'] = default_ignored_words
        logger.info(f"Set ignored words: {default_ignored_words}")

    if not os.getenv('LIVEKIT_MIN_CONFIDENCE'):
        os.environ['LIVEKIT_MIN_CONFIDENCE'] = '0.5'
        logger.info("Set minimum confidence: 0.5")

    if not os.getenv('LIVEKIT_BUFFER_WINDOW_MS'):
        os.environ['LIVEKIT_BUFFER_WINDOW_MS'] = '200'
        logger.info("Set buffer window: 200ms")

    if not os.getenv('LIVEKIT_ENABLE_LOGGING'):
        os.environ['LIVEKIT_ENABLE_LOGGING'] = 'true'
        logger.info("Enabled interruption logging")


class IntelligentVoiceAgent(Agent):
    """
    Extended VoiceAgent with built-in intelligent interruption handling.

    This is an alternative approach that directly extends VoiceAgent.
    """

    def __init__(self, *args, **kwargs):
        """Initialize with interruption handler"""
        super().__init__(*args, **kwargs)

        # Initialize interruption handler
        config = InterruptionConfig()
        self._interruption_handler = InterruptionHandler(config)

        logger.info("IntelligentVoiceAgent initialized")

    async def _handle_user_speech(self, transcript: str, confidence: float = 1.0):
        """
        Handle user speech with intelligent filtering.

        This method would need to be integrated with the actual VAD/STT pipeline.
        """
        # Check if agent is currently speaking
        if self._activity and hasattr(self._activity, '_current_speech'):
            agent_speaking = bool(self._activity._current_speech)
            self._interruption_handler.set_agent_speaking(agent_speaking)

        # Determine if this should cause an interruption
        should_interrupt, int_type = self._interruption_handler.should_interrupt(
            transcript=transcript,
            confidence=confidence
        )

        if should_interrupt:
            logger.info(f"Processing interruption: '{transcript}' (type: {int_type})")
            # Process normally
            return True
        else:
            logger.info(f"Filtered filler: '{transcript}'")
            return False


def create_intelligent_agent(
    vad: vad.VAD,
    stt: stt.STT,
    llm: llm.LLM,
    tts: tts.TTS,
    **kwargs
) -> Agent:
    """
    Factory function to create an intelligent voice agent.

    Args:
        vad: Voice Activity Detector
        stt: Speech-to-Text engine
        llm: Language Model
        tts: Text-to-Speech engine
        **kwargs: Additional arguments for Agent

    Returns:
        Agent with intelligent interruption handling
    """
    # Apply the patch to use our extended AgentActivity
    patch_livekit_agent()

    # Create and return the agent
    agent = Agent(
        vad=vad,
        stt=stt,
        llm=llm,
        tts=tts,
        **kwargs
    )

    logger.info("Created intelligent voice agent with filler filtering")
    return agent


if __name__ == "__main__":
    # Set up logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    # Run the agent
    cli.run_app(
        WorkerOptions(
            entrypoint_fnc=entrypoint,
            # Add any other worker options here
        ),
    )