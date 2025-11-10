"""
LiveKit Voice Interruption Handler
This module provides intelligent interruption handling for LiveKit agents by filtering
out filler words while the agent is speaking.
"""

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import List, Optional, Set, Callable, Any
from enum import Enum

logger = logging.getLogger(__name__)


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

    # Minimum confidence score for transcription to be considered
    min_confidence: float = 0.5

    # Time window (ms) to buffer transcriptions before making decision
    buffer_window_ms: int = 200

    # Whether to log ignored and genuine interruptions
    enable_logging: bool = True

    # Language-specific filler words (can be extended)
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
    Handles intelligent interruption filtering for LiveKit agents.

    This class acts as a middleware layer that intercepts VAD/transcription events
    and decides whether they should trigger an actual interruption.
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
        Determine if the given transcript should cause an interruption.

        Args:
            transcript: The transcribed text
            confidence: Confidence score of the transcription (0-1)
            language: Language code for language-specific filtering

        Returns:
            Tuple of (should_interrupt, interruption_type)
        """
        self._stats['total_events'] += 1

        # If agent is not speaking, all speech is valid
        if not self._agent_speaking:
            if self.config.enable_logging:
                logger.debug(f"Agent not speaking, allowing: '{transcript}'")
            return True, InterruptionType.GENUINE

        # Check confidence threshold
        if confidence < self.config.min_confidence:
            self._stats['low_confidence_ignored'] += 1
            if self.config.enable_logging:
                logger.debug(f"Low confidence ({confidence:.2f}), ignoring: '{transcript}'")
            return False, InterruptionType.LOW_CONFIDENCE

        # Clean and tokenize the transcript
        words = self._tokenize_transcript(transcript)

        # Get all applicable filler words (general + language-specific)
        all_fillers = self.config.ignored_words.union(
            self.config.get_language_fillers(language)
        )

        # Check if all words are fillers
        filler_words = [w for w in words if w.lower() in all_fillers]
        non_filler_words = [w for w in words if w.lower() not in all_fillers]

        if not non_filler_words:
            # All words are fillers - ignore
            self._stats['ignored_fillers'] += 1
            if self.config.enable_logging:
                logger.info(f"Ignored filler(s): '{transcript}'")
            return False, InterruptionType.FILLER

        elif filler_words and non_filler_words:
            # Mixed content - allow interruption
            self._stats['mixed_interruptions'] += 1
            if self.config.enable_logging:
                logger.info(f"Mixed content, allowing interruption: '{transcript}'")
            return True, InterruptionType.MIXED

        else:
            # No fillers - genuine interruption
            self._stats['genuine_interruptions'] += 1
            if self.config.enable_logging:
                logger.info(f"Genuine interruption: '{transcript}'")
            return True, InterruptionType.GENUINE

    async def handle_transcription_event(self,
                                        transcript: str,
                                        confidence: float = 1.0,
                                        language: str = 'en',
                                        callback: Optional[Callable] = None) -> bool:
        """
        Handle a transcription event with buffering support.

        Args:
            transcript: The transcribed text
            confidence: Confidence score
            language: Language code
            callback: Optional callback to execute if interruption should occur

        Returns:
            Whether an interruption was triggered
        """
        # Add to buffer
        self._buffer.append({
            'transcript': transcript,
            'confidence': confidence,
            'language': language,
            'timestamp': time.time()
        })

        # Cancel existing buffer task if any
        if self._buffer_task:
            self._buffer_task.cancel()

        # Start new buffer task
        self._buffer_task = asyncio.create_task(
            self._process_buffer(callback)
        )

        return True

    async def _process_buffer(self, callback: Optional[Callable] = None):
        """Process buffered transcriptions after the buffer window"""
        await asyncio.sleep(self.config.buffer_window_ms / 1000.0)

        if not self._buffer:
            return

        # Combine all buffered transcriptions
        combined_transcript = ' '.join([b['transcript'] for b in self._buffer])
        avg_confidence = sum(b['confidence'] for b in self._buffer) / len(self._buffer)
        language = self._buffer[0]['language']  # Use first language

        # Clear buffer
        self._buffer.clear()

        # Check if we should interrupt
        should_interrupt, int_type = self.should_interrupt(
            combined_transcript, avg_confidence, language
        )

        if should_interrupt and callback:
            await callback() if asyncio.iscoroutinefunction(callback) else callback()

    def _tokenize_transcript(self, transcript: str) -> List[str]:
        """Tokenize transcript into words"""
        # Simple tokenization - can be improved with better NLP
        import re
        words = re.findall(r'\b\w+\b', transcript.lower())
        return words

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