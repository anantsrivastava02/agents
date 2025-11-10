"""
Test suite for the LiveKit Intelligent Interruption Handler
Tests all scenarios mentioned in the requirements.
"""

import asyncio
import pytest
import logging
from unittest.mock import Mock, AsyncMock, patch
from interruption_handler import (
    InterruptionHandler,
    InterruptionConfig,
    InterruptionType
)

# Set up logging for tests
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)


class TestInterruptionHandler:
    """Test cases for the InterruptionHandler class"""

    def setup_method(self):
        """Set up test fixtures"""
        self.config = InterruptionConfig(
            ignored_words={'uh', 'umm', 'hmm', 'haan'},
            min_confidence=0.5,
            buffer_window_ms=200,
            enable_logging=True
        )
        self.handler = InterruptionHandler(self.config)

    def test_initialization(self):
        """Test handler initialization"""
        assert self.handler is not None
        assert self.handler.config == self.config
        assert not self.handler.agent_speaking
        assert self.handler.get_stats()['total_events'] == 0

    def test_filler_while_agent_speaks(self):
        """Test Scenario 1: User filler while agent speaks - should ignore"""
        self.handler.set_agent_speaking(True)

        # Test various fillers
        test_cases = [
            ("uh", False, InterruptionType.FILLER),
            ("umm", False, InterruptionType.FILLER),
            ("hmm", False, InterruptionType.FILLER),
            ("haan", False, InterruptionType.FILLER),
            ("uh umm", False, InterruptionType.FILLER),
        ]

        for transcript, expected_interrupt, expected_type in test_cases:
            should_interrupt, int_type = self.handler.should_interrupt(
                transcript, confidence=0.9
            )
            assert should_interrupt == expected_interrupt, f"Failed for: {transcript}"
            assert int_type == expected_type, f"Wrong type for: {transcript}"

        stats = self.handler.get_stats()
        assert stats['ignored_fillers'] == 5
        assert stats['genuine_interruptions'] == 0

    def test_real_interruption_while_agent_speaks(self):
        """Test Scenario 2: User real interruption - should allow"""
        self.handler.set_agent_speaking(True)

        test_cases = [
            ("wait one second", True, InterruptionType.GENUINE),
            ("no not that one", True, InterruptionType.GENUINE),
            ("stop", True, InterruptionType.GENUINE),
            ("actually wait", True, InterruptionType.GENUINE),
        ]

        for transcript, expected_interrupt, expected_type in test_cases:
            should_interrupt, int_type = self.handler.should_interrupt(
                transcript, confidence=0.9
            )
            assert should_interrupt == expected_interrupt, f"Failed for: {transcript}"
            assert int_type == expected_type, f"Wrong type for: {transcript}"

        stats = self.handler.get_stats()
        assert stats['genuine_interruptions'] == 4

    def test_filler_while_agent_quiet(self):
        """Test Scenario 3: User filler while agent quiet - should register"""
        self.handler.set_agent_speaking(False)

        test_cases = [
            ("umm", True, InterruptionType.GENUINE),
            ("hmm", True, InterruptionType.GENUINE),
            ("uh", True, InterruptionType.GENUINE),
        ]

        for transcript, expected_interrupt, expected_type in test_cases:
            should_interrupt, int_type = self.handler.should_interrupt(
                transcript, confidence=0.9
            )
            assert should_interrupt == expected_interrupt, f"Failed for: {transcript}"
            # When agent is not speaking, even fillers are considered genuine
            assert int_type == InterruptionType.GENUINE, f"Wrong type for: {transcript}"

    def test_mixed_filler_and_command(self):
        """Test Scenario 4: Mixed filler and command - should allow"""
        self.handler.set_agent_speaking(True)

        test_cases = [
            ("umm okay stop", True, InterruptionType.MIXED),
            ("uh wait a second", True, InterruptionType.MIXED),
            ("hmm no that's wrong", True, InterruptionType.MIXED),
        ]

        for transcript, expected_interrupt, expected_type in test_cases:
            should_interrupt, int_type = self.handler.should_interrupt(
                transcript, confidence=0.9
            )
            assert should_interrupt == expected_interrupt, f"Failed for: {transcript}"
            assert int_type == expected_type, f"Wrong type for: {transcript}"

        stats = self.handler.get_stats()
        assert stats['mixed_interruptions'] == 3

    def test_low_confidence_filtering(self):
        """Test Scenario 5: Background murmur with low confidence - should ignore"""
        self.handler.set_agent_speaking(True)

        test_cases = [
            ("hmm yeah", 0.3, False, InterruptionType.LOW_CONFIDENCE),
            ("something unclear", 0.2, False, InterruptionType.LOW_CONFIDENCE),
            ("wait", 0.4, False, InterruptionType.LOW_CONFIDENCE),
        ]

        for transcript, confidence, expected_interrupt, expected_type in test_cases:
            should_interrupt, int_type = self.handler.should_interrupt(
                transcript, confidence=confidence
            )
            assert should_interrupt == expected_interrupt, f"Failed for: {transcript}"
            assert int_type == expected_type, f"Wrong type for: {transcript}"

        stats = self.handler.get_stats()
        assert stats['low_confidence_ignored'] == 3

    def test_high_confidence_accepted(self):
        """Test high confidence transcripts are accepted"""
        self.handler.set_agent_speaking(True)

        should_interrupt, int_type = self.handler.should_interrupt(
            "stop right there", confidence=0.95
        )
        assert should_interrupt == True
        assert int_type == InterruptionType.GENUINE

    def test_dynamic_word_list_update(self):
        """Test dynamic updating of ignored words list"""
        # Add new words
        self.config.update_ignored_words(['test', 'word'], append=True)
        assert 'test' in self.config.ignored_words
        assert 'word' in self.config.ignored_words
        assert 'uh' in self.config.ignored_words  # Original word still there

        # Replace words entirely
        self.config.update_ignored_words(['new', 'list'], append=False)
        assert 'new' in self.config.ignored_words
        assert 'list' in self.config.ignored_words
        assert 'uh' not in self.config.ignored_words  # Original word removed

    def test_language_specific_fillers(self):
        """Test language-specific filler detection"""
        self.handler.set_agent_speaking(True)

        # English fillers
        should_interrupt, _ = self.handler.should_interrupt(
            "uh", confidence=0.9, language='en'
        )
        assert not should_interrupt

        # Hindi fillers
        should_interrupt, _ = self.handler.should_interrupt(
            "achha", confidence=0.9, language='hi'
        )
        assert not should_interrupt  # If 'achha' is in Hindi fillers

    def test_statistics_tracking(self):
        """Test that statistics are properly tracked"""
        self.handler.reset_stats()
        initial_stats = self.handler.get_stats()
        assert all(v == 0 for v in initial_stats.values())

        # Generate some events
        self.handler.set_agent_speaking(True)
        self.handler.should_interrupt("uh", 0.9)  # Filler
        self.handler.should_interrupt("stop", 0.9)  # Genuine
        self.handler.should_interrupt("umm wait", 0.9)  # Mixed
        self.handler.should_interrupt("unclear", 0.3)  # Low confidence

        stats = self.handler.get_stats()
        assert stats['total_events'] == 4
        assert stats['ignored_fillers'] == 1
        assert stats['genuine_interruptions'] == 1
        assert stats['mixed_interruptions'] == 1
        assert stats['low_confidence_ignored'] == 1

    @pytest.mark.asyncio
    async def test_buffered_transcription_handling(self):
        """Test buffered transcription processing"""
        callback_called = False

        async def mock_callback():
            nonlocal callback_called
            callback_called = True

        self.handler.set_agent_speaking(True)

        # Send a genuine interruption
        await self.handler.handle_transcription_event(
            "stop please",
            confidence=0.9,
            callback=mock_callback
        )

        # Wait for buffer to process
        await asyncio.sleep(0.3)  # Buffer window is 200ms

        assert callback_called, "Callback should have been called for genuine interruption"

    @pytest.mark.asyncio
    async def test_buffered_filler_not_triggering_callback(self):
        """Test that fillers don't trigger callback"""
        callback_called = False

        async def mock_callback():
            nonlocal callback_called
            callback_called = True

        self.handler.set_agent_speaking(True)

        # Send a filler
        await self.handler.handle_transcription_event(
            "umm",
            confidence=0.9,
            callback=mock_callback
        )

        # Wait for buffer to process
        await asyncio.sleep(0.3)

        assert not callback_called, "Callback should not be called for fillers"

    def test_edge_cases(self):
        """Test various edge cases"""
        self.handler.set_agent_speaking(True)

        # Empty transcript
        should_interrupt, _ = self.handler.should_interrupt("", 0.9)
        assert should_interrupt  # Empty counts as genuine (no fillers)

        # Only spaces
        should_interrupt, _ = self.handler.should_interrupt("   ", 0.9)
        assert should_interrupt

        # Mixed case fillers
        should_interrupt, _ = self.handler.should_interrupt("UMM", 0.9)
        assert not should_interrupt

        should_interrupt, _ = self.handler.should_interrupt("Uh", 0.9)
        assert not should_interrupt

        # Multiple spaces between words
        should_interrupt, _ = self.handler.should_interrupt("umm    hmm", 0.9)
        assert not should_interrupt


class TestInterruptionConfig:
    """Test cases for InterruptionConfig"""

    def test_default_configuration(self):
        """Test default configuration values"""
        config = InterruptionConfig()

        assert 'uh' in config.ignored_words
        assert 'umm' in config.ignored_words
        assert 'hmm' in config.ignored_words
        assert config.min_confidence == 0.5
        assert config.buffer_window_ms == 200
        assert config.enable_logging == True

    def test_language_fillers(self):
        """Test language-specific filler retrieval"""
        config = InterruptionConfig()

        # Test English fillers
        en_fillers = config.get_language_fillers('en')
        assert 'uh' in en_fillers
        assert 'umm' in en_fillers

        # Test Hindi fillers
        hi_fillers = config.get_language_fillers('hi')
        assert 'haan' in hi_fillers

        # Test unknown language
        unknown_fillers = config.get_language_fillers('xyz')
        assert unknown_fillers == set()


class TestIntegrationScenarios:
    """Integration tests for complete scenarios"""

    def setup_method(self):
        """Set up for integration tests"""
        self.config = InterruptionConfig()
        self.handler = InterruptionHandler(self.config)

    def test_complete_conversation_flow(self):
        """Test a complete conversation flow"""
        # Agent starts speaking
        self.handler.set_agent_speaking(True)

        # User makes filler sounds - should be ignored
        results = []
        results.append(self.handler.should_interrupt("uh", 0.9))
        results.append(self.handler.should_interrupt("hmm", 0.9))

        assert all(not r[0] for r in results[:2])  # All should be ignored

        # User actually interrupts
        should_interrupt, _ = self.handler.should_interrupt("wait stop", 0.9)
        assert should_interrupt

        # Agent stops speaking
        self.handler.set_agent_speaking(False)

        # Now user fillers should be registered
        should_interrupt, _ = self.handler.should_interrupt("umm", 0.9)
        assert should_interrupt

    def test_rapid_speech_handling(self):
        """Test handling of rapid speech changes"""
        self.handler.set_agent_speaking(True)

        # Rapid alternation between fillers and content
        transcripts = [
            ("uh", False),
            ("wait", True),
            ("umm", False),
            ("no stop", True),
            ("hmm", False),
            ("actually", True),
        ]

        for transcript, expected in transcripts:
            should_interrupt, _ = self.handler.should_interrupt(transcript, 0.9)
            assert should_interrupt == expected, f"Failed for: {transcript}"


if __name__ == "__main__":
    # Run tests
    pytest.main([__file__, "-v", "--tb=short"])