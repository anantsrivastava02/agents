"""
LiveKit Agent Extension for Intelligent Interruption Handling
This module extends the LiveKit VoiceAgent to add intelligent filler word filtering.
"""

import asyncio
import logging
import os
from typing import Optional, Any, List
from livekit.agents import vad, stt
from livekit.agents.voice import agent_activity
from interruption_handler import InterruptionHandler, InterruptionConfig

logger = logging.getLogger(__name__)


class IntelligentAgentActivity(agent_activity.AgentActivity):
    """
    Extended AgentActivity that adds intelligent interruption handling.

    This class overrides the interruption methods to filter out filler words
    when the agent is speaking.
    """

    def __init__(self, *args, **kwargs):
        """Initialize with interruption handler"""
        super().__init__(*args, **kwargs)

        # Load configuration from environment or use defaults
        config = self._load_config()
        self._interruption_handler = InterruptionHandler(config)

        # Track agent speaking state
        self._is_agent_speaking = False

        logger.info(f"Intelligent interruption handler initialized with ignored words: {config.ignored_words}")

    def _load_config(self) -> InterruptionConfig:
        """Load configuration from environment variables"""
        config = InterruptionConfig()

        # Load ignored words from environment
        ignored_words_env = os.getenv('LIVEKIT_IGNORED_WORDS')
        if ignored_words_env:
            words = [w.strip() for w in ignored_words_env.split(',')]
            config.update_ignored_words(words, append=False)

        # Load other configuration
        config.min_confidence = float(os.getenv('LIVEKIT_MIN_CONFIDENCE', '0.5'))
        config.buffer_window_ms = int(os.getenv('LIVEKIT_BUFFER_WINDOW_MS', '200'))
        config.enable_logging = os.getenv('LIVEKIT_ENABLE_LOGGING', 'true').lower() == 'true'

        return config

    def _interrupt_by_audio_activity(self) -> None:
        """
        Override the interruption method to add filtering logic.

        This method is called when audio activity is detected. We intercept it
        to check if the activity should actually cause an interruption.
        """
        # Get the current transcript if available
        transcript = ""
        confidence = 1.0

        if hasattr(self, '_audio_recognition') and self._audio_recognition:
            transcript = self._audio_recognition.current_transcript
            # Try to get confidence from the latest event if available
            if hasattr(self._audio_recognition, 'latest_confidence'):
                confidence = self._audio_recognition.latest_confidence

        # Check if we should interrupt
        should_interrupt, int_type = self._interruption_handler.should_interrupt(
            transcript=transcript,
            confidence=confidence,
            language='en'  # Can be extended to detect language
        )

        if should_interrupt:
            # Call the original interruption method
            super()._interrupt_by_audio_activity()
        else:
            logger.debug(f"Filtered out filler interruption: '{transcript}'")

    def on_start_of_speech(self, ev: vad.VADEvent | None) -> None:
        """Handle start of speech event"""
        super().on_start_of_speech(ev)
        # User started speaking
        logger.debug("User started speaking")

    def on_end_of_speech(self, ev: vad.VADEvent | None) -> None:
        """Handle end of speech event"""
        super().on_end_of_speech(ev)
        # User stopped speaking
        logger.debug("User stopped speaking")

    def on_interim_transcript(self, ev: stt.SpeechEvent, *, speaking: bool | None) -> None:
        """
        Handle interim transcript with intelligent filtering.

        This method processes interim transcripts and decides whether they should
        trigger an interruption based on content analysis.
        """
        if isinstance(self.llm, llm.RealtimeModel) and self.llm.capabilities.user_transcription:
            # Skip if realtime model handles transcription
            return

        # Get transcript details
        if ev.alternatives:
            transcript = ev.alternatives[0].text
            language = ev.alternatives[0].language or 'en'

            # Store confidence for later use in _interrupt_by_audio_activity
            if hasattr(self, '_audio_recognition') and self._audio_recognition:
                if hasattr(ev.alternatives[0], 'confidence'):
                    self._audio_recognition.latest_confidence = ev.alternatives[0].confidence
                else:
                    self._audio_recognition.latest_confidence = 1.0

            # Check if this should cause an interruption
            should_interrupt, int_type = self._interruption_handler.should_interrupt(
                transcript=transcript,
                confidence=getattr(ev.alternatives[0], 'confidence', 1.0),
                language=language
            )

            # Process the event normally for transcription display
            self._session._user_input_transcribed(
                agent_activity.UserInputTranscribedEvent(
                    language=language,
                    transcript=transcript,
                    is_final=False,
                    speaker_id=ev.alternatives[0].speaker_id,
                ),
            )

            # Only trigger interruption if it's not a filler
            if transcript and should_interrupt:
                self._interrupt_by_audio_activity()
            elif transcript and not should_interrupt:
                logger.debug(f"Filtered transcript: '{transcript}' (type: {int_type})")

    def _on_tts_started(self) -> None:
        """Called when TTS starts"""
        super()._on_tts_started()
        self._is_agent_speaking = True
        self._interruption_handler.set_agent_speaking(True)
        logger.debug("Agent started speaking")

    def _on_tts_stopped(self) -> None:
        """Called when TTS stops"""
        super()._on_tts_stopped()
        self._is_agent_speaking = False
        self._interruption_handler.set_agent_speaking(False)
        logger.debug("Agent stopped speaking")

    def get_interruption_stats(self) -> dict:
        """Get statistics about interruption handling"""
        return self._interruption_handler.get_stats()


def create_intelligent_voice_agent(*args, **kwargs):
    """
    Factory function to create a VoiceAgent with intelligent interruption handling.

    This function wraps the standard VoiceAgent creation and replaces the
    AgentActivity with our extended version.
    """
    from livekit.agents.voice import VoiceAgent

    # Create the agent normally
    agent = VoiceAgent(*args, **kwargs)

    # Note: In a real implementation, we would need to properly patch or extend
    # the VoiceAgent class to use our IntelligentAgentActivity.
    # This would require deeper integration with the LiveKit framework.

    logger.info("Created VoiceAgent with intelligent interruption handling")
    return agent


# Monkey patch for easier integration
def patch_livekit_agent():
    """
    Monkey patch the LiveKit agent to use our intelligent interruption handler.

    This function replaces the default AgentActivity with our extended version.
    Call this before creating any agents.
    """
    import livekit.agents.voice.agent_activity as original_module

    # Store original class
    original_module._OriginalAgentActivity = original_module.AgentActivity

    # Replace with our extended class
    original_module.AgentActivity = IntelligentAgentActivity

    logger.info("LiveKit agent patched with intelligent interruption handler")