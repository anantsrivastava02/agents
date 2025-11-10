"""
LiveKit Intelligent Interruption Handler - Main Implementation
This is the complete solution for the SalesCode.ai Challenge

This module integrates with LiveKit Agents to provide intelligent interruption handling
that filters out filler words while maintaining responsiveness to genuine interruptions.
"""

import asyncio
import logging
import os
import time
from dataclasses import dataclass, field
from typing import List, Optional, Set, Callable, Any
from enum import Enum

# Import LiveKit components
from livekit import agents, rtc
from livekit.agents import vad, stt
from livekit.agents.voice import agent_activity, VoiceAgent

logger = logging.getLogger(__name__)


# ============================================================================
# CORE INTERRUPTION HANDLER
# ============================================================================

class InterruptionType(Enum):
    """Types of interruption events"""
    FILLER = "filler"
    GENUINE = "genuine"
    MIXED = "mixed"
    LOW_CONFIDENCE = "low_confidence"


@dataclass
class InterruptionConfig:
    """Configuration for interruption handling"""

    # Filler words to ignore when agent is speaking
    ignored_words: Set[str] = field(default_factory=lambda: {
        'uh', 'umm', 'hmm', 'haan', 'ah', 'oh', 'eh', 'erm',
        'uhh', 'um', 'hm', 'mm', 'mhm', 'aha', 'yeah', 'ok', 'okay'
    })

    # Minimum confidence score for transcription
    min_confidence: float = 0.5

    # Time window (ms) to buffer transcriptions
    buffer_window_ms: int = 200

    # Enable logging
    enable_logging: bool = True

    # Language-specific filler words
    language_fillers: dict = field(default_factory=lambda: {
        'en': {'uh', 'umm', 'hmm', 'ah', 'oh', 'eh', 'erm'},
        'hi': {'haan', 'hmm', 'achha', 'theek'},
        'es': {'eh', 'em', 'este', 'pues'},
        'fr': {'euh', 'heu', 'ben', 'bah'},
    })

    def update_ignored_words(self, words: List[str], append: bool = True):
        """Dynamically update the ignored words list"""
        if append:
            self.ignored_words.update(words)
        else:
            self.ignored_words = set(words)

    def get_language_fillers(self, language: str = 'en') -> Set[str]:
        """Get language-specific filler words"""
        return self.language_fillers.get(language, set())


class InterruptionHandler:
    """
    Core handler for intelligent interruption filtering.
    This is the main logic that decides whether to allow or filter interruptions.
    """

    def __init__(self, config: Optional[InterruptionConfig] = None):
        """Initialize the interruption handler"""
        self.config = config or InterruptionConfig()
        self._agent_speaking = False
        self._buffer = []
        self._buffer_task: Optional[asyncio.Task] = None
        self._stats = {
            'total_events': 0,
            'ignored_fillers': 0,
            'genuine_interruptions': 0,
            'mixed_interruptions': 0,
            'low_confidence_ignored': 0
        }

    @property
    def agent_speaking(self) -> bool:
        """Check if agent is currently speaking"""
        return self._agent_speaking

    def set_agent_speaking(self, speaking: bool):
        """Update agent speaking state"""
        self._agent_speaking = speaking
        if self.config.enable_logging:
            logger.debug(f"Agent speaking state changed to: {speaking}")

    def should_interrupt(self,
                        transcript: str,
                        confidence: float = 1.0,
                        language: str = 'en') -> tuple[bool, InterruptionType]:
        """
        Main decision logic: Determine if the transcript should cause an interruption.

        This is the core of the solution - it implements the requirements:
        1. Ignore fillers when agent is speaking
        2. Allow fillers when agent is quiet
        3. Always allow genuine interruptions
        4. Handle mixed content (filler + command)
        5. Filter low confidence transcripts

        Returns:
            Tuple of (should_interrupt, interruption_type)
        """
        self._stats['total_events'] += 1

        # REQUIREMENT: Register fillers as valid speech when agent is quiet
        if not self._agent_speaking:
            if self.config.enable_logging:
                logger.debug(f"Agent not speaking, allowing: '{transcript}'")
            return True, InterruptionType.GENUINE

        # REQUIREMENT: Filter low confidence transcripts
        if confidence < self.config.min_confidence:
            self._stats['low_confidence_ignored'] += 1
            if self.config.enable_logging:
                logger.debug(f"Low confidence ({confidence:.2f}), ignoring: '{transcript}'")
            return False, InterruptionType.LOW_CONFIDENCE

        # Tokenize the transcript
        import re
        words = re.findall(r'\b\w+\b', transcript.lower())

        # Get all applicable filler words (general + language-specific)
        all_fillers = self.config.ignored_words.union(
            self.config.get_language_fillers(language)
        )

        # Classify words
        filler_words = [w for w in words if w.lower() in all_fillers]
        non_filler_words = [w for w in words if w.lower() not in all_fillers]

        # REQUIREMENT: Ignore filler-only transcripts when agent is speaking
        if not non_filler_words:
            self._stats['ignored_fillers'] += 1
            if self.config.enable_logging:
                logger.info(f"Ignored filler(s): '{transcript}'")
            return False, InterruptionType.FILLER

        # REQUIREMENT: Allow mixed content (filler + command)
        elif filler_words and non_filler_words:
            self._stats['mixed_interruptions'] += 1
            if self.config.enable_logging:
                logger.info(f"Mixed content, allowing interruption: '{transcript}'")
            return True, InterruptionType.MIXED

        # REQUIREMENT: Allow genuine interruptions
        else:
            self._stats['genuine_interruptions'] += 1
            if self.config.enable_logging:
                logger.info(f"Genuine interruption: '{transcript}'")
            return True, InterruptionType.GENUINE

    def get_stats(self) -> dict:
        """Get interruption handling statistics"""
        return self._stats.copy()

    def reset_stats(self):
        """Reset statistics"""
        self._stats = {
            'total_events': 0,
            'ignored_fillers': 0,
            'genuine_interruptions': 0,
            'mixed_interruptions': 0,
            'low_confidence_ignored': 0
        }


# ============================================================================
# LIVEKIT AGENT EXTENSION
# ============================================================================

class IntelligentAgentActivity(agent_activity.AgentActivity):
    """
    Extended AgentActivity that integrates the interruption handler with LiveKit.

    This class overrides key methods in the LiveKit agent to add intelligent
    interruption filtering without modifying the core SDK.
    """

    def __init__(self, *args, **kwargs):
        """Initialize with interruption handler"""
        super().__init__(*args, **kwargs)

        # Load configuration from environment or use defaults
        config = self._load_config()
        self._interruption_handler = InterruptionHandler(config)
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

        This is the key integration point - we intercept the interruption
        decision and apply our filtering logic before allowing it to proceed.
        """
        # Get the current transcript if available
        transcript = ""
        confidence = 1.0

        if hasattr(self, '_audio_recognition') and self._audio_recognition:
            transcript = self._audio_recognition.current_transcript
            # Try to get confidence from the latest event
            if hasattr(self._audio_recognition, 'latest_confidence'):
                confidence = self._audio_recognition.latest_confidence

        # Apply our filtering logic
        should_interrupt, int_type = self._interruption_handler.should_interrupt(
            transcript=transcript,
            confidence=confidence,
            language='en'
        )

        if should_interrupt:
            # Call the original interruption method
            super()._interrupt_by_audio_activity()
        else:
            logger.debug(f"Filtered out filler interruption: '{transcript}'")

    def on_interim_transcript(self, ev: stt.SpeechEvent, *, speaking: bool | None) -> None:
        """
        Handle interim transcript with intelligent filtering.

        This processes transcripts and decides whether they should trigger
        an interruption based on our filtering logic.
        """
        # Skip if realtime model handles transcription
        if hasattr(self, 'llm'):
            from livekit.agents import llm
            if isinstance(self.llm, llm.RealtimeModel) and self.llm.capabilities.user_transcription:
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
            if hasattr(self, '_session'):
                from livekit.agents.voice.events import UserInputTranscribedEvent
                self._session._user_input_transcribed(
                    UserInputTranscribedEvent(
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

    def on_start_of_speech(self, ev: vad.VADEvent | None) -> None:
        """Track when user starts speaking"""
        super().on_start_of_speech(ev)
        logger.debug("User started speaking")

    def on_end_of_speech(self, ev: vad.VADEvent | None) -> None:
        """Track when user stops speaking"""
        super().on_end_of_speech(ev)
        logger.debug("User stopped speaking")

    def _on_tts_started(self) -> None:
        """Track when agent starts speaking"""
        if hasattr(super(), '_on_tts_started'):
            super()._on_tts_started()
        self._is_agent_speaking = True
        self._interruption_handler.set_agent_speaking(True)
        logger.debug("Agent started speaking")

    def _on_tts_stopped(self) -> None:
        """Track when agent stops speaking"""
        if hasattr(super(), '_on_tts_stopped'):
            super()._on_tts_stopped()
        self._is_agent_speaking = False
        self._interruption_handler.set_agent_speaking(False)
        logger.debug("Agent stopped speaking")

    def get_interruption_stats(self) -> dict:
        """Get statistics about interruption handling"""
        return self._interruption_handler.get_stats()


# ============================================================================
# INTEGRATION HELPER
# ============================================================================

def patch_livekit_agent():
    """
    Monkey patch the LiveKit agent to use our intelligent interruption handler.

    Call this before creating any agents to enable the intelligent interruption
    filtering across your entire application.

    Usage:
        patch_livekit_agent()
        agent = VoiceAgent(...)  # Will now use intelligent interruption handling
    """
    import livekit.agents.voice.agent_activity as original_module

    # Store original class
    original_module._OriginalAgentActivity = original_module.AgentActivity

    # Replace with our extended class
    original_module.AgentActivity = IntelligentAgentActivity

    logger.info("LiveKit agent patched with intelligent interruption handler")


# ============================================================================
# USAGE EXAMPLE
# ============================================================================

def setup_intelligent_agent():
    """
    Example of how to set up an agent with intelligent interruption handling.
    """
    # Configure via environment variables
    os.environ['LIVEKIT_IGNORED_WORDS'] = 'uh,umm,hmm,haan,ah,oh,eh,erm'
    os.environ['LIVEKIT_MIN_CONFIDENCE'] = '0.5'
    os.environ['LIVEKIT_BUFFER_WINDOW_MS'] = '200'
    os.environ['LIVEKIT_ENABLE_LOGGING'] = 'true'

    # Apply the patch
    patch_livekit_agent()

    # Now create your agent normally - it will have intelligent interruption handling
    # agent = VoiceAgent(
    #     vad=your_vad,
    #     stt=your_stt,
    #     llm=your_llm,
    #     tts=your_tts,
    #     allow_interruptions=True  # Our handler will filter intelligently
    # )

    logger.info("Intelligent agent configured and ready")


if __name__ == "__main__":
    # Set up logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    # Quick test of the core logic
    config = InterruptionConfig()
    handler = InterruptionHandler(config)

    print("Testing Interruption Handler")
    print("=" * 50)

    # Test scenarios
    handler.set_agent_speaking(True)

    # Should ignore fillers
    should_int, int_type = handler.should_interrupt("uh", 0.9)
    print(f"'uh' while speaking: {should_int} ({int_type.value})")

    # Should allow real interruptions
    should_int, int_type = handler.should_interrupt("wait stop", 0.9)
    print(f"'wait stop' while speaking: {should_int} ({int_type.value})")

    # Should allow mixed content
    should_int, int_type = handler.should_interrupt("umm wait", 0.9)
    print(f"'umm wait' while speaking: {should_int} ({int_type.value})")

    # Should filter low confidence
    should_int, int_type = handler.should_interrupt("something", 0.3)
    print(f"'something' (low conf): {should_int} ({int_type.value})")

    handler.set_agent_speaking(False)

    # Should allow fillers when quiet
    should_int, int_type = handler.should_interrupt("umm", 0.9)
    print(f"'umm' while quiet: {should_int} ({int_type.value})")

    print("\nStatistics:", handler.get_stats())
    print("=" * 50)
    print("Solution ready for integration with LiveKit Agents!")